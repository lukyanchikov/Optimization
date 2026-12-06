# ============================================================
# THERMAL UNIT COMMITMENT MODEL — PYOMO
# ============================================================

# Import required libraries.
from pathlib import Path
import time
import pandas as pd
import pyomo.environ as pyo


# ============================================================
# 1. PROJECT DIRECTORIES
# ============================================================

# Define the project root directory.
ROOT = Path.cwd()

# Define the input data directory.
DATA = ROOT / "MP" / "data"

# Define the output directory for optimization results.
OUT = ROOT / "MP" / "results" / "pyomo"

# Create the output directory if it does not exist.
OUT.mkdir(parents=True, exist_ok=True)


# ============================================================
# 2. BUILD THE PYOMO MODEL
# ============================================================

def build_model():

    # Read generator characteristics and index by generator.
    gd = pd.read_csv(DATA / "generators.csv").set_index("generator")

    # Read hourly system demand and reserve requirements.
    sd = pd.read_csv(DATA / "system.csv").set_index("hour")

    # Define the sets of generators and hourly periods.
    G = list(gd.index)
    T = list(sd.index)

    # Convert generator parameters into dictionaries.
    par = {c: gd[c].to_dict() for c in gd.columns}

    # Store hourly demand and reserve requirements.
    D = sd["demand_mw"].to_dict()
    R = sd["reserve_requirement_mw"].to_dict()

    # Initialize the concrete Pyomo model.
    m = pyo.ConcreteModel()

    # Define generator and time-period sets.
    m.G = pyo.Set(initialize=G, ordered=True)
    m.T = pyo.Set(initialize=T, ordered=True)

    # --------------------------------------------------------
    # 2.1 Decision variables
    # --------------------------------------------------------

    # Power generation in MW.
    m.p = pyo.Var(m.G, m.T, domain=pyo.NonNegativeReals)

    # Unit commitment status: 1 = online, 0 = offline.
    m.u = pyo.Var(m.G, m.T, domain=pyo.Binary)

    # Startup decision: 1 = startup, 0 = otherwise.
    m.y = pyo.Var(m.G, m.T, domain=pyo.Binary)

    # Shutdown decision: 1 = shutdown, 0 = otherwise.
    m.z = pyo.Var(m.G, m.T, domain=pyo.Binary)

    # --------------------------------------------------------
    # 2.2 Objective function
    # --------------------------------------------------------

    # Minimize total operating costs:
    # variable generation costs, no-load costs,
    # startup costs, and shutdown costs.
    m.obj = pyo.Objective(expr=sum(
        par["marginal_cost_per_mwh"][g]*m.p[g,t]
        + par["no_load_cost_per_h"][g]*m.u[g,t]
        + par["startup_cost"][g]*m.y[g,t]
        + par["shutdown_cost"][g]*m.z[g,t]
        for g in G for t in T))

    # --------------------------------------------------------
    # 2.3 Demand balance
    # --------------------------------------------------------

    # Total generation must equal demand in every hour.
    m.balance = pyo.Constraint(
        m.T,
        rule=lambda m,t: sum(m.p[g,t] for g in G)==D[t]
    )

    # --------------------------------------------------------
    # 2.4 Generation capacity limits
    # --------------------------------------------------------

    # Enforce minimum generation when a unit is online.
    m.pmin = pyo.Constraint(
        m.G,m.T,
        rule=lambda m,g,t: m.p[g,t]>=par["p_min_mw"][g]*m.u[g,t]
    )

    # Enforce maximum generation capacity.
    m.pmax = pyo.Constraint(
        m.G,m.T,
        rule=lambda m,g,t: m.p[g,t]<=par["p_max_mw"][g]*m.u[g,t]
    )

    # --------------------------------------------------------
    # 2.5 Commitment transition
    # --------------------------------------------------------

    # Link commitment status to startup and shutdown decisions.
    # Initial commitment status is used in the first hour.
    m.transition = pyo.Constraint(
        m.G,m.T,
        rule=lambda m,g,t:
        m.u[g,t]-(par["initial_on"][g] if t==T[0] else m.u[g,T[T.index(t)-1]])==m.y[g,t]-m.z[g,t]
    )

    # Prevent simultaneous startup and shutdown.
    m.start_stop = pyo.Constraint(
        m.G,m.T,
        rule=lambda m,g,t:m.y[g,t]+m.z[g,t]<=1
    )

    # --------------------------------------------------------
    # 2.6 Ramp-up constraints
    # --------------------------------------------------------

    # Limit generation increases between consecutive hours.
    # Initial generation and commitment are used in the first hour.
    m.ramp_up = pyo.Constraint(
        m.G,m.T,
        rule=lambda m,g,t:
        m.p[g,t]-(par["initial_power_mw"][g] if t==T[0] else m.p[g,T[T.index(t)-1]])
        <=par["ramp_up_mw_per_h"][g]*(par["initial_on"][g] if t==T[0] else m.u[g,T[T.index(t)-1]])
        +par["startup_ramp_mw"][g]*m.y[g,t]
    )

    # --------------------------------------------------------
    # 2.7 Ramp-down constraints
    # --------------------------------------------------------

    # Limit generation decreases between consecutive hours.
    m.ramp_down = pyo.Constraint(
        m.G,m.T,
        rule=lambda m,g,t:
        (par["initial_power_mw"][g] if t==T[0] else m.p[g,T[T.index(t)-1]])-m.p[g,t]
        <=par["ramp_down_mw_per_h"][g]*m.u[g,t]+par["shutdown_ramp_mw"][g]*m.z[g,t]
    )

    # --------------------------------------------------------
    # 2.8 Minimum up-time constraints
    # --------------------------------------------------------

    # Ensure that startup decisions satisfy minimum up-time.
    m.min_up = pyo.Constraint(
        m.G,m.T,
        rule=lambda m,g,t:
        sum(m.y[g,k] for k in T if max(T[0],t-int(par["min_up_h"][g])+1)<=k<=t)<=m.u[g,t]
    )

    # --------------------------------------------------------
    # 2.9 Minimum down-time constraints
    # --------------------------------------------------------

    # Ensure that shutdown decisions satisfy minimum down-time.
    m.min_down = pyo.Constraint(
        m.G,m.T,
        rule=lambda m,g,t:
        sum(m.z[g,k] for k in T if max(T[0],t-int(par["min_down_h"][g])+1)<=k<=t)<=1-m.u[g,t]
    )

    # --------------------------------------------------------
    # 2.10 Initial residual up-time and down-time
    # --------------------------------------------------------

    # Create a constraint list for initial operating obligations.
    m.initial_residual = pyo.ConstraintList()

    # Process initial operating conditions for each generator.
    for g in G:

        # If initially online, calculate remaining minimum up-time.
        if par["initial_on"][g]>=0.5:
            n=max(0,int(par["min_up_h"][g]-par["initial_up_h"][g]))

            # Keep the unit online during the remaining obligation.
            for t in T[:n]:
                m.initial_residual.add(m.u[g,t]==1)

        # If initially offline, calculate remaining minimum down-time.
        else:
            n=max(0,int(par["min_down_h"][g]-par["initial_down_h"][g]))

            # Keep the unit offline during the remaining obligation.
            for t in T[:n]:
                m.initial_residual.add(m.u[g,t]==0)

    # --------------------------------------------------------
    # 2.11 Spinning reserve requirement
    # --------------------------------------------------------

    # Ensure online unused generation capacity meets reserve demand.
    m.reserve = pyo.Constraint(
        m.T,
        rule=lambda m,t:
        sum(par["p_max_mw"][g]*m.u[g,t]-m.p[g,t] for g in G)>=R[t]
    )

    # Return the completed model.
    return m


# ============================================================
# 3. SOLVER SELECTION
# ============================================================

# Available solvers:
# Index 0 = Gurobi
# Index 1 = CPLEX
solvers = ["gurobi", "cplex"]

# Select the solver.
choice = 1

# Build the optimization model.
m = build_model()

# Initialize the selected solver.
opt = pyo.SolverFactory(solvers[choice])


# ============================================================
# 4. OPTIMIZATION
# ============================================================

# Record the optimization start time.
st = time.perf_counter()

# Solve the model and display the solver log.
res = opt.solve(m, tee=True)

# Calculate elapsed optimization time.
elapsed = time.perf_counter()-st

# Display solver status and termination condition.
print("Solver:", solvers[choice], "Status:", res.solver.status, "Termination:", res.solver.termination_condition)

# Check whether the solver found an acceptable solution.
# This condition is deliberately kept on ONE line.
if res.solver.termination_condition not in (pyo.TerminationCondition.optimal, pyo.TerminationCondition.feasible):
    raise RuntimeError("No feasible solution reported; inspect solver output.")

# Display the objective function value.
print("Objective:", pyo.value(m.obj))

# Display optimization execution time.
print("Wall time (s):", round(elapsed,4))


# ============================================================
# 5. EXTRACT RESULTS
# ============================================================

# Extract generation, commitment, startup, and shutdown decisions
# for every generator and hourly period.
rows = [
    {
        "generator":g,
        "hour":t,
        "power_mw":pyo.value(m.p[g,t]),
        "on":round(pyo.value(m.u[g,t])),
        "startup":round(pyo.value(m.y[g,t])),
        "shutdown":round(pyo.value(m.z[g,t]))
    }
    for g in m.G
    for t in m.T
]


# ============================================================
# 6. EXPORT RESULTS
# ============================================================

# Define the output filename using the selected solver.
path = OUT / f"schedule_{solvers[choice]}.csv"

# Save the optimization schedule as a CSV file.
pd.DataFrame(rows).to_csv(path,index=False)

# Display the output file location.
print("Schedule:",path)