"""The fake company: applications, permissions, the hidden business roles and the SoD rules.

The business roles here are the *ground truth* the generator plants. Mining never sees them; they
are only used to measure how well the clustering recovers them (ARI).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PermissionDef:
    code: str
    risk_level: int  # 1 low .. 3 high

    @property
    def application(self) -> str:
        return self.code.split(".", 1)[0]


@dataclass(frozen=True)
class RoleDef:
    name: str
    department: str
    permissions: frozenset[str]
    weight: float  # share of the workforce holding this role as primary role


@dataclass(frozen=True)
class SodRuleDef:
    name: str
    permission_a: str
    permission_b: str
    severity: str  # low | medium | high


PERMISSIONS: tuple[PermissionDef, ...] = (
    # ERP / finance
    PermissionDef("ERP.gl.read", 1),
    PermissionDef("ERP.gl.post", 2),
    PermissionDef("ERP.journal.create", 2),
    PermissionDef("ERP.journal.approve", 3),
    PermissionDef("ERP.vendor.create", 3),
    PermissionDef("ERP.vendor.edit", 2),
    PermissionDef("ERP.invoice.create", 2),
    PermissionDef("ERP.invoice.approve", 3),
    PermissionDef("ERP.payment.create", 3),
    PermissionDef("ERP.payment.approve", 3),
    PermissionDef("ERP.budget.read", 1),
    PermissionDef("ERP.budget.approve", 3),
    PermissionDef("ERP.report.finance", 1),
    # HR
    PermissionDef("HR.employee.read", 1),
    PermissionDef("HR.employee.edit", 2),
    PermissionDef("HR.salary.read", 2),
    PermissionDef("HR.payroll.run", 3),
    PermissionDef("HR.payroll.approve", 3),
    PermissionDef("HR.leave.approve", 1),
    PermissionDef("HR.recruit.manage", 1),
    # CRM / sales
    PermissionDef("CRM.contact.read", 1),
    PermissionDef("CRM.contact.edit", 1),
    PermissionDef("CRM.lead.create", 1),
    PermissionDef("CRM.deal.create", 2),
    PermissionDef("CRM.deal.close", 2),
    PermissionDef("CRM.discount.approve", 3),
    PermissionDef("CRM.forecast.read", 1),
    PermissionDef("CRM.report.sales", 1),
    # IT
    PermissionDef("IT.ticket.read", 1),
    PermissionDef("IT.ticket.resolve", 1),
    PermissionDef("IT.ad.reset_password", 2),
    PermissionDef("IT.ad.unlock", 1),
    PermissionDef("IT.ad.group_admin", 3),
    PermissionDef("IT.server.read", 1),
    PermissionDef("IT.server.admin", 3),
    PermissionDef("IT.backup.manage", 2),
    PermissionDef("IT.firewall.edit", 3),
    # Everyone (birthright access) and one orphan high-risk permission no role should hold
    PermissionDef("MAIL.access", 1),
    PermissionDef("INTRANET.read", 1),
    PermissionDef("DOC.sharepoint.admin", 3),
)

BIRTHRIGHT: frozenset[str] = frozenset({"MAIL.access", "INTRANET.read"})


def _role(name: str, department: str, weight: float, *perms: str) -> RoleDef:
    return RoleDef(name, department, frozenset(perms) | BIRTHRIGHT, weight)


ROLES: tuple[RoleDef, ...] = (
    _role("Accountant", "Finance", 0.12,
          "ERP.gl.read", "ERP.gl.post", "ERP.journal.create", "ERP.invoice.create",
          "ERP.budget.read", "ERP.report.finance"),
    _role("AP Clerk", "Finance", 0.14,
          "ERP.gl.read", "ERP.vendor.create", "ERP.vendor.edit", "ERP.invoice.create",
          "ERP.payment.create"),
    _role("Finance Manager", "Finance", 0.04,
          "ERP.gl.read", "ERP.journal.approve", "ERP.invoice.approve", "ERP.payment.approve",
          "ERP.budget.read", "ERP.budget.approve", "ERP.report.finance", "HR.payroll.approve"),
    _role("HR Officer", "Human Resources", 0.10,
          "HR.employee.read", "HR.employee.edit", "HR.salary.read", "HR.payroll.run",
          "HR.leave.approve", "HR.recruit.manage"),
    _role("Sales Rep", "Sales", 0.30,
          "CRM.contact.read", "CRM.contact.edit", "CRM.lead.create", "CRM.deal.create",
          "CRM.deal.close", "CRM.forecast.read"),
    _role("Sales Manager", "Sales", 0.05,
          "CRM.contact.read", "CRM.forecast.read", "CRM.report.sales", "CRM.discount.approve",
          "HR.employee.read", "HR.leave.approve"),
    _role("Helpdesk", "IT", 0.16,
          "IT.ticket.read", "IT.ticket.resolve", "IT.ad.reset_password", "IT.ad.unlock",
          "IT.server.read"),
    _role("Sysadmin", "IT", 0.09,
          "IT.ticket.read", "IT.server.read", "IT.server.admin", "IT.backup.manage",
          "IT.firewall.edit", "IT.ad.group_admin"),
)

SOD_RULES: tuple[SodRuleDef, ...] = (
    SodRuleDef("Create vendor vs approve payment", "ERP.vendor.create", "ERP.payment.approve",
               "high"),
    SodRuleDef("Create payment vs approve payment", "ERP.payment.create", "ERP.payment.approve",
               "high"),
    SodRuleDef("Edit employee vs approve payroll", "HR.employee.edit", "HR.payroll.approve",
               "high"),
    SodRuleDef("Reset AD password vs server admin", "IT.ad.reset_password", "IT.server.admin",
               "medium"),
    SodRuleDef("Close deal vs approve discount", "CRM.deal.close", "CRM.discount.approve",
               "medium"),
)

PERMISSION_CODES: frozenset[str] = frozenset(p.code for p in PERMISSIONS)


def validate_catalog() -> None:
    """Fail fast if the catalogue is inconsistent (unknown codes, toxic true roles)."""
    for role in ROLES:
        unknown = role.permissions - PERMISSION_CODES
        if unknown:
            raise ValueError(f"role {role.name} uses unknown permissions {sorted(unknown)}")
        for rule in SOD_RULES:
            if {rule.permission_a, rule.permission_b} <= role.permissions:
                raise ValueError(f"true role {role.name} breaks SoD rule {rule.name!r}")
    for rule in SOD_RULES:
        if not {rule.permission_a, rule.permission_b} <= PERMISSION_CODES:
            raise ValueError(f"SoD rule {rule.name!r} uses unknown permissions")
    total = sum(r.weight for r in ROLES)
    if abs(total - 1.0) > 1e-9:
        raise ValueError(f"role weights must sum to 1, got {total}")


validate_catalog()
