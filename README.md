# Thermal Unit Commitment — Pyomo

## 1. Overview

This project implements a deterministic, 24-hour thermal Unit Commitment (UC) optimization model using Python, Pyomo, and a mixed-integer linear programming (MILP) solver.

The model determines the hourly generation schedule and commitment status of thermal generating units while minimizing total operating costs and satisfying system demand, generation capacity, ramping, minimum up-time, minimum down-time, and spinning reserve constraints.

The implementation is designed as an educational and research-oriented prototype for studying thermal unit commitment and comparing optimization results under different solver configurations.

The illustrative dataset contains five thermal generating units. It is an engineering-style example and does not represent a published ISO/RTO benchmark or actual power system operating data.

## 2. Project Structure

    project/
    |
    +-- data/
    |   +-- generators.csv
    |   +-- system.csv
    |
    +-- python/
        +-- model_pyomo.py
    
    working directory/
    |
    +-- MP/
        +-- data/
        |   +-- generators.csv
        |   +-- system.csv
        |
        +-- results/
            +-- pyomo/

- `data/generators.csv`: Generator technical and economic parameters (master version).
- `data/system.csv`: Hourly demand and spinning reserve requirements (master version).
- `python/model_pyomo.py`: Pyomo implementation of the thermal unit commitment model.
- `MP/data/generators.csv`: Generator technical and economic parameters (runtime version).
- `MP/data/system.csv`: Hourly demand and spinning reserve requirements (runtime version).
- `MP/results/pyomo/`: Directory containing exported optimization schedules.

The script uses the current working directory as the runtime root. Run the script from the project root so that the relative input and output paths resolve correctly.

## 3. Mathematical Formulation

### 3.1 Sets

- G: Set of thermal generating units.
- T: Set of hourly optimization periods, from hour 1 to hour 24.

### 3.2 Parameters

Generator-specific parameters:

- Pmin[g]: Minimum generation capacity of generator g (MW).
- Pmax[g]: Maximum generation capacity of generator g (MW).
- c_var[g]: Variable generation cost ($/MWh).
- c_nl[g]: No-load cost ($/h).
- c_su[g]: Startup cost.
- c_sd[g]: Shutdown cost.
- RU[g]: Ramp-up limit (MW/h).
- RD[g]: Ramp-down limit (MW/h).
- SU[g]: Startup ramp capability (MW).
- SD[g]: Shutdown ramp capability (MW).
- UT[g]: Minimum up-time (h).
- DT[g]: Minimum down-time (h).
- u0[g]: Initial commitment status.
- p0[g]: Initial generation output (MW).
- UT0[g]: Time spent online before the beginning of the optimization horizon (h).
- DT0[g]: Time spent offline before the beginning of the optimization horizon (h).

System parameters:

- D[t]: Electricity demand in period t (MW).
- R[t]: Spinning reserve requirement in period t (MW).

### 3.3 Decision Variables

- p[g,t]: Power generation of unit g in period t (MW), nonnegative.
- u[g,t]: Commitment status of unit g in period t (binary: 1 = online, 0 = offline).
- y[g,t]: Startup indicator (binary: 1 = startup, 0 = otherwise).
- z[g,t]: Shutdown indicator (binary: 1 = shutdown, 0 = otherwise).

### 3.4 Objective Function

Minimize total operating costs over all generators and hourly periods.

Total cost consists of:

- Variable generation cost: c_var[g] multiplied by p[g,t].
- No-load cost: c_nl[g] multiplied by u[g,t].
- Startup cost: c_su[g] multiplied by y[g,t].
- Shutdown cost: c_sd[g] multiplied by z[g,t].

The objective is the sum of these four cost components across all generators and hours.

### 3.5 Constraints

**Demand balance**

Total generation must equal system electricity demand in every hour:

    Sum of p[g,t] over all generators g = D[t]

**Generation capacity limits**

Generation must remain between the minimum and maximum output limits whenever a unit is committed:

    p[g,t] >= Pmin[g] * u[g,t]

    p[g,t] <= Pmax[g] * u[g,t]

**Commitment transitions**

The current commitment status is linked to the previous commitment status through startup and shutdown decisions:

    u[g,t] - u[g,t-1] = y[g,t] - z[g,t]

For the first period, the initial commitment status u0[g] is used instead of the previous-period commitment.

**Startup and shutdown exclusivity**

A generator cannot start up and shut down simultaneously:

    y[g,t] + z[g,t] <= 1

**Ramp-up limits**

Generation increases between consecutive periods are restricted by the ramp-up limit and startup ramp capability.

For the first period, initial generation and initial commitment status are used.

**Ramp-down limits**

Generation decreases between consecutive periods are restricted by the ramp-down limit and shutdown ramp capability.

For the first period, initial generation is used.

**Minimum up-time**

A generator must remain online for its minimum up-time following a startup, subject to the modeled horizon.

**Minimum down-time**

A generator must remain offline for its minimum down-time following a shutdown, subject to the modeled horizon.

**Initial residual up-time and down-time**

The model accounts for minimum up-time or down-time obligations that remain from before the beginning of the optimization horizon.

**Spinning reserve**

The unused generation capacity of committed units must satisfy the hourly spinning reserve requirement:

    Sum of (Pmax[g] * u[g,t] - p[g,t]) over all generators g >= R[t]

## 4. Input Data

The model requires two CSV files.

### 4.1 generators.csv

This file contains generator-specific technical and economic parameters.

The following column names are required:

- `generator`: Generator identifier.
- `p_min_mw`: Minimum generation capacity (MW).
- `p_max_mw`: Maximum generation capacity (MW).
- `marginal_cost_per_mwh`: Variable generation cost.
- `no_load_cost_per_h`: No-load cost per hour.
- `startup_cost`: Startup cost.
- `shutdown_cost`: Shutdown cost.
- `ramp_up_mw_per_h`: Ramp-up limit (MW/h).
- `ramp_down_mw_per_h`: Ramp-down limit (MW/h).
- `startup_ramp_mw`: Startup ramp capability (MW).
- `shutdown_ramp_mw`: Shutdown ramp capability (MW).
- `min_up_h`: Minimum up-time (h).
- `min_down_h`: Minimum down-time (h).
- `initial_on`: Initial commitment status.
- `initial_power_mw`: Initial generation output (MW).
- `initial_up_h`: Time online before the horizon (h).
- `initial_down_h`: Time offline before the horizon (h).

### 4.2 system.csv

This file contains hourly system requirements.

The following column names are required:

- `hour`: Hourly period identifier.
- `demand_mw`: Electricity demand (MW).
- `reserve_requirement_mw`: Spinning reserve requirement (MW).

The model expects hourly periods ordered consistently with the input data.

## 5. Software Requirements

The implementation requires:

- Python 3.
- Pyomo.
- pandas.
- A compatible MILP solver.

Supported solver choices in the script:

- Gurobi.
- IBM ILOG CPLEX.

The solver must be installed, accessible, and appropriately licensed.

## 6. Running the Model

The implementation is contained in:

    python/model_pyomo.py

The solver is selected directly in the script:

    solvers = ["gurobi", "cplex"]
    choice = 1

The selection is:

- `choice = 0`: Gurobi.
- `choice = 1`: CPLEX.

To use Gurobi, set `choice = 0`.

To use CPLEX, set `choice = 1`.

Run the complete script from the project root:

    python/model_pyomo.py

The script:

1. Reads the generator and system input data.
2. Builds the Pyomo optimization model.
3. Initializes the selected solver.
4. Solves the optimization problem.
5. Displays the solver status and termination condition.
6. Checks whether an acceptable solution was reported.
7. Displays the objective value and execution time.
8. Extracts the hourly generation and commitment decisions.
9. Exports the optimization schedule to CSV.

## 7. Output Files

The optimization schedule is exported to:

    MP/results/pyomo/

The output filename depends on the selected solver:

- `schedule_gurobi.csv`
- `schedule_cplex.csv`

The output CSV contains the following columns:

- `generator`: Generator identifier.
- `hour`: Hourly period.
- `power_mw`: Optimized generation output (MW).
- `on`: Commitment status.
- `startup`: Startup decision.
- `shutdown`: Shutdown decision.

The script also prints:

- Selected solver.
- Solver status.
- Termination condition.
- Objective function value.
- Wall-clock optimization time.
- Output file location.

## 8. Model Scope and Limitations

The implementation represents a simplified thermal unit commitment problem.

Its main assumptions and limitations are:

- The optimization horizon consists of 24 hourly periods.
- The system is represented as a single bus.
- Transmission network constraints and transmission losses are excluded.
- Renewable generation, energy storage, and demand response are not modeled.
- Emissions and fuel supply constraints are excluded.
- Reserve response-time deliverability is not explicitly modeled.
- Startup costs are represented by a single startup cost category.
- Minimum up-time and down-time obligations are enforced within the modeled horizon.
- The model does not include terminal look-ahead periods or terminal penalties for obligations extending beyond the horizon.

Consequently, the resulting schedules should be interpreted as solutions to the specified illustrative UC problem, not as production-grade operational schedules.

## 9. Interpreting Optimization Results

The exported schedule can be used to examine:

- Hourly generation dispatch.
- Generator commitment patterns.
- Startup and shutdown events.
- Utilization of generating capacity.
- Satisfaction of demand and reserve requirements.
- Total operating cost.

When comparing results from Gurobi and CPLEX, the objective values and feasibility status should be considered alongside the generation schedules.

Different solvers may return different commitment and dispatch schedules when multiple optimal solutions exist. Such differences do not necessarily indicate inconsistent optimization results.

MILP dual values should not be interpreted directly as ordinary electricity market marginal prices. For marginal-price analysis, a common approach is to fix the commitment decisions and solve the resulting continuous linear dispatch problem.

## 10. Intended Use

This project is intended for educational, research, and prototyping purposes, including:

- Understanding thermal unit commitment formulations.
- Learning mixed-integer optimization with Pyomo.
- Examining the impact of technical generator constraints on dispatch.
- Comparing solver performance.
- Developing extensions to more detailed power system optimization models.

The implementation is not intended to replace commercial-grade production scheduling or real-time power system operation tools.