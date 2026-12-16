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
