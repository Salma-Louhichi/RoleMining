namespace RoleMiner.Api.Dtos;

public sealed record PagedResult<T>(IReadOnlyList<T> Items, int Page, int PageSize, int TotalCount)
{
    public int TotalPages => PageSize == 0 ? 0 : (int)Math.Ceiling(TotalCount / (double)PageSize);
}

public sealed record UserDto(int Id, string Username, string Department, string JobTitle, string Source,
    int PermissionCount);

public sealed record UserPermissionDto(int PermissionId, string Code, string Application, byte RiskLevel,
    // "role" when explained by the user's mined role in the latest run, otherwise "direct"
    string Origin, string? RoleName, DateTime GrantedAt);

public sealed record UserPermissionsDto(int UserId, string Username, int? MiningRunId,
    IReadOnlyList<UserPermissionDto> Permissions);

public sealed record PermissionDto(int Id, string Code, string Application, byte RiskLevel, int HolderCount);

public sealed record MiningRunDto(int Id, DateTime StartedAt, string Algorithm, string ParamsJson, int RoleCount,
    double Silhouette, double Coverage, int DirectGrants, double? Ari);

public sealed record RolePermissionDto(int PermissionId, string Code, double Support);

public sealed record RoleMemberDto(int UserId, string Username);

public sealed record RuleRefDto(int Id, string Name, string Severity);

public sealed record CandidateRoleDto(int Id, string Name, int MemberCount, IReadOnlyList<RolePermissionDto> Permissions,
    IReadOnlyList<RoleMemberDto> Members,
    // SoD rules this proposed role would break if it were made official (a toxic role)
    IReadOnlyList<RuleRefDto> ToxicRules);

public sealed record SodRuleDto(int Id, string Name, int PermissionAId, string PermissionACode, int PermissionBId,
    string PermissionBCode, string Severity);

public sealed record CreateSodRuleRequest(string Name, int PermissionAId, int PermissionBId, string Severity);

public sealed record SodViolationDto(int RuleId, string RuleName, string Severity, int UserId, string Username);

public sealed record AccessCheckRequest(int UserId, int PermissionId);

public sealed record ConflictDto(int RuleId, string RuleName, string Severity, int ConflictingPermissionId,
    string ConflictingPermissionCode);

public sealed record AccessCheckResponse(int UserId, int PermissionId, string PermissionCode, bool AlreadyHeld,
    bool Allowed, IReadOnlyList<ConflictDto> Conflicts);

public sealed record LastRunDto(int Id, DateTime StartedAt, string Algorithm, int RoleCount, double Coverage,
    double Silhouette, int DirectGrants, double? Ari);

public sealed record SummaryDto(int Users, int Permissions, int Grants, int SodRules, int Violations,
    int UsersInViolation, IReadOnlyDictionary<string, int> ViolationsBySeverity, LastRunDto? LastRun);
