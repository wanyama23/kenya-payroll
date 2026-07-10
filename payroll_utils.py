# payroll_utils.py
from typing import Dict

# --- Configurable rates and caps (update when laws change) ---
NSSF_EMPLOYEE_CAP = 6480.00        # employee NSSF cap per month (KES)
SHIF_RATE = 0.0275                 # SHIF rate (2.75%)
SHIF_MIN = 300.00                  # SHIF minimum (KES)
HOUSING_LEVY_RATE = 0.015          # Housing levy (1.5%)
PERSONAL_RELIEF = 2400.00          # Monthly personal relief (KES)

# PAYE monthly brackets (upper bound, rate). Replace with official brackets if they change.
PAYE_BRACKETS = [
    (24000.00, 0.10),
    (32333.00, 0.25),
    (500000.00, 0.30),
    (800000.00, 0.325),
    (float("inf"), 0.35),
]


def _tax_on_band(taxable: float, lower: float, upper: float, rate: float) -> float:
    if taxable <= lower:
        return 0.0
    taxable_in_band = min(taxable, upper) - lower
    return taxable_in_band * rate


def compute_paye_monthly(taxable_monthly: float) -> float:
    """
    Compute PAYE on monthly taxable income using PAYE_BRACKETS and PERSONAL_RELIEF.
    Returns rounded PAYE (>= 0).
    """
    tax = 0.0
    lower = 0.0
    for upper, rate in PAYE_BRACKETS:
        tax += _tax_on_band(taxable_monthly, lower, upper, rate)
        lower = upper
        if taxable_monthly <= upper:
            break
    tax -= PERSONAL_RELIEF
    return round(max(0.0, tax), 2)


def compute_statutory_deductions(basic_salary: float) -> Dict[str, float]:
    """
    Given monthly basic_salary, return a dict with:
    basic_salary, nssf, shif, housing_levy, paye, total_deductions, net_pay
    """
    basic = float(basic_salary or 0.0)

    # NSSF employee share (capped)
    # If your jurisdiction uses a different formula, replace this with the correct one.
    nssf_employee = round(min(basic * 0.06, NSSF_EMPLOYEE_CAP), 2)

    # SHIF: 2.75% of gross, minimum KES 300
    shif = round(max(basic * SHIF_RATE, SHIF_MIN), 2)

    # Housing levy: 1.5% employee
    housing_levy = round(basic * HOUSING_LEVY_RATE, 2)

    # PAYE taxable income = gross - (nssf_employee + housing_levy)
    taxable = max(0.0, basic - nssf_employee - housing_levy)
    paye = compute_paye_monthly(taxable)

    total_deductions = round(nssf_employee + shif + housing_levy + paye, 2)
    net_pay = round(max(0.0, basic - total_deductions), 2)

    return {
        "basic_salary": round(basic, 2),
        "nssf": nssf_employee,
        "shif": shif,
        "housing_levy": housing_levy,
        "paye": paye,
        "total_deductions": total_deductions,
        "net_pay": net_pay,
    }
