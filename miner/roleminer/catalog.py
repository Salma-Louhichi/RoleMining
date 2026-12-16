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
