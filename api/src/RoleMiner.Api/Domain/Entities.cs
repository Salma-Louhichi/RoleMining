namespace RoleMiner.Api.Domain;

public class User
{
    public int Id { get; set; }
    public required string Username { get; set; }
    public required string Department { get; set; }
    public required string JobTitle { get; set; }
    /// <summary>Where the identity came from: synthetic | keycloak.</summary>
    public string Source { get; set; } = "synthetic";
    /// <summary>The planted business role (synthetic data only). Used to evaluate mining, never as input.</summary>
    public string? TrueRole { get; set; }
    public List<UserPermission> Permissions { get; set; } = [];
}

public class Permission
{
    public int Id { get; set; }
    public required string Code { get; set; }
    public required string Application { get; set; }
    /// <summary>1 low .. 3 high.</summary>
    public byte RiskLevel { get; set; } = 1;
}

public class UserPermission
{
    public int UserId { get; set; }
    public int PermissionId { get; set; }
    public DateTime GrantedAt { get; set; }
    public User User { get; set; } = null!;
    public Permission Permission { get; set; } = null!;
}

public class MiningRun
{
    public int Id { get; set; }
    public DateTime StartedAt { get; set; }
    public required string Algorithm { get; set; }
    public required string ParamsJson { get; set; }
    public int RoleCount { get; set; }
    public double Silhouette { get; set; }
    /// <summary>Share of grants explained by the user's mined role.</summary>
    public double Coverage { get; set; }
    /// <summary>Grants not explained by any role: what access reviews should look at.</summary>
    public int DirectGrants { get; set; }
    /// <summary>Adjusted Rand index against the true roles (synthetic data only).</summary>
    public double? Ari { get; set; }
    public List<CandidateRole> Roles { get; set; } = [];
}

public class CandidateRole
{
    public int Id { get; set; }
    public int RunId { get; set; }
    public required string Name { get; set; }
    public int MemberCount { get; set; }
    public MiningRun Run { get; set; } = null!;
    public List<CandidateRolePermission> Permissions { get; set; } = [];
    public List<CandidateRoleMember> Members { get; set; } = [];
}

public class CandidateRolePermission
{
    public int RoleId { get; set; }
    public int PermissionId { get; set; }
    /// <summary>Share of the role's members holding this permission.</summary>
    public double Support { get; set; }
    public Permission Permission { get; set; } = null!;
}

public class CandidateRoleMember
{
    public int RoleId { get; set; }
    public int UserId { get; set; }
    public User User { get; set; } = null!;
}

public static class Severity
{
    public const string Low = "low";
    public const string Medium = "medium";
    public const string High = "high";
    public static readonly IReadOnlyList<string> All = [Low, Medium, High];
    public static bool IsValid(string? value) => value is not null && All.Contains(value);
}

public class SodRule
{
    public int Id { get; set; }
    public required string Name { get; set; }
    public int PermissionAId { get; set; }
    public int PermissionBId { get; set; }
    public required string Severity { get; set; }
    public Permission PermissionA { get; set; } = null!;
    public Permission PermissionB { get; set; } = null!;
}

/// <summary>Row of the SodViolations view: a user holding both permissions of a rule.</summary>
public class SodViolation
{
    public int RuleId { get; set; }
    public required string RuleName { get; set; }
    public required string Severity { get; set; }
    public int UserId { get; set; }
}
