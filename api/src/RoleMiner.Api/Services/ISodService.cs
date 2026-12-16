namespace RoleMiner.Api.Services;

/// <summary>The parts of an SoD rule the checks need. Rules are symmetric: A with B == B with A.</summary>
public sealed record SodRuleInfo(int Id, string Name, int PermissionAId, int PermissionBId, string Severity)
{
    public bool Involves(int permissionId) => PermissionAId == permissionId || PermissionBId == permissionId;

    public int Other(int permissionId) => PermissionAId == permissionId ? PermissionBId : PermissionAId;

    public bool SamePair(int a, int b) =>
        (PermissionAId == a && PermissionBId == b) || (PermissionAId == b && PermissionBId == a);
}

/// <summary>A rule that a (requested) grant would break, and which held permission it clashes with.</summary>
public sealed record SodConflict(SodRuleInfo Rule, int ConflictingPermissionId);

public sealed record AccessCheckOutcome(bool AlreadyHeld, IReadOnlyList<SodConflict> Conflicts)
{
    public bool Allowed => Conflicts.Count == 0;
}

/// <summary>Segregation of Duties logic. Pure: callers load rules and grants, so it is testable without a database.</summary>
public interface ISodService
{
    /// <summary>Preventive check: would granting <paramref name="requestedPermissionId"/> to a user who holds
    /// <paramref name="heldPermissionIds"/> break a rule?</summary>
    AccessCheckOutcome CheckAccessRequest(IReadOnlyCollection<int> heldPermissionIds, int requestedPermissionId,
        IEnumerable<SodRuleInfo> rules);

    /// <summary>Detective check: rules for which the set holds both sides (a user's grants, or a mined role).</summary>
    IReadOnlyList<SodRuleInfo> FindViolatedRules(IReadOnlyCollection<int> permissionIds, IEnumerable<SodRuleInfo> rules);

    /// <summary>Validates a new rule against the catalogue and the existing rules. Empty result = valid.</summary>
    IDictionary<string, string[]> ValidateNewRule(Dtos.CreateSodRuleRequest request, ISet<int> knownPermissionIds,
        IEnumerable<SodRuleInfo> existingRules);
}
