using RoleMiner.Api.Dtos;
using RoleMiner.Api.Services;

namespace RoleMiner.UnitTests;

public class SodServiceTests
{
    // permission ids used in the tests
    private const int VendorCreate = 1, PaymentCreate = 2, PaymentApprove = 3, ResetPassword = 4, ServerAdmin = 5,
        GlRead = 6;

    private static readonly SodRuleInfo VendorVsApprove = new(10, "Create vendor vs approve payment", VendorCreate,
        PaymentApprove, "high");
    private static readonly SodRuleInfo PaymentVsApprove = new(11, "Create payment vs approve payment", PaymentCreate,
        PaymentApprove, "high");
    private static readonly SodRuleInfo ResetVsAdmin = new(12, "Reset AD password vs server admin", ResetPassword,
        ServerAdmin, "medium");

    private static readonly SodRuleInfo[] Rules = [ResetVsAdmin, VendorVsApprove, PaymentVsApprove];

    private readonly SodService _sut = new();

    [Fact]
    public void No_conflict_when_user_holds_nothing_related()
    {
        var outcome = _sut.CheckAccessRequest([GlRead], PaymentApprove, Rules);

        Assert.True(outcome.Allowed);
        Assert.False(outcome.AlreadyHeld);
        Assert.Empty(outcome.Conflicts);
    }

    [Fact]
    public void One_conflict_is_reported_with_the_clashing_permission()
    {
        var outcome = _sut.CheckAccessRequest([GlRead, ResetPassword], ServerAdmin, Rules);

        Assert.False(outcome.Allowed);
        var conflict = Assert.Single(outcome.Conflicts);
        Assert.Equal(ResetVsAdmin, conflict.Rule);
        Assert.Equal(ResetPassword, conflict.ConflictingPermissionId);
    }

    [Theory]
    [InlineData(VendorCreate, PaymentApprove)] // request side B while holding side A
    [InlineData(PaymentApprove, VendorCreate)] // request side A while holding side B
    public void Rules_apply_in_both_directions(int held, int requested)
    {
        var outcome = _sut.CheckAccessRequest([held], requested, Rules);

        Assert.False(outcome.Allowed);
        Assert.Equal(VendorVsApprove.Id, Assert.Single(outcome.Conflicts).Rule.Id);
    }

    [Fact]
    public void Several_conflicts_are_all_returned_high_severity_first()
    {
        var outcome = _sut.CheckAccessRequest([VendorCreate, PaymentCreate], PaymentApprove, Rules);

        Assert.Equal([10, 11], outcome.Conflicts.Select(c => c.Rule.Id));
    }

    [Fact]
    public void Already_held_permission_is_flagged_and_existing_conflicts_still_reported()
    {
        var outcome = _sut.CheckAccessRequest([PaymentApprove, PaymentCreate], PaymentApprove, Rules);

        Assert.True(outcome.AlreadyHeld);
        Assert.False(outcome.Allowed);
        Assert.Equal(PaymentVsApprove, Assert.Single(outcome.Conflicts).Rule);
    }

    [Fact]
    public void Already_held_permission_without_conflict_is_allowed()
    {
        var outcome = _sut.CheckAccessRequest([GlRead], GlRead, Rules);

        Assert.True(outcome.AlreadyHeld);
        Assert.True(outcome.Allowed);
    }

    [Fact]
    public void No_rules_means_everything_is_allowed()
    {
        Assert.True(_sut.CheckAccessRequest([VendorCreate], PaymentApprove, []).Allowed);
    }

    [Fact]
    public void Toxic_role_detection_finds_rules_with_both_sides_in_the_set()
    {
        var toxic = _sut.FindViolatedRules([VendorCreate, PaymentCreate, PaymentApprove, GlRead], Rules);

        Assert.Equal([10, 11], toxic.Select(r => r.Id));
        Assert.Empty(_sut.FindViolatedRules([VendorCreate, PaymentCreate, GlRead], Rules));
    }
}
