using Microsoft.EntityFrameworkCore;
using RoleMiner.Api.Domain;

namespace RoleMiner.Api.Data;

public class AppDbContext(DbContextOptions<AppDbContext> options) : DbContext(options)
{
    public DbSet<User> Users => Set<User>();
    public DbSet<Permission> Permissions => Set<Permission>();
    public DbSet<UserPermission> UserPermissions => Set<UserPermission>();
    public DbSet<MiningRun> MiningRuns => Set<MiningRun>();
    public DbSet<CandidateRole> CandidateRoles => Set<CandidateRole>();
    public DbSet<CandidateRolePermission> CandidateRolePermissions => Set<CandidateRolePermission>();
    public DbSet<CandidateRoleMember> CandidateRoleMembers => Set<CandidateRoleMember>();
    public DbSet<SodRule> SodRules => Set<SodRule>();
    public DbSet<SodViolation> SodViolations => Set<SodViolation>();

    protected override void OnModelCreating(ModelBuilder b)
    {
        b.Entity<User>(e =>
        {
            e.ToTable("Users");
            e.Property(x => x.Username).HasMaxLength(100);
            e.HasIndex(x => x.Username).IsUnique();
            e.Property(x => x.Department).HasMaxLength(100);
            e.Property(x => x.JobTitle).HasMaxLength(100);
            e.Property(x => x.Source).HasMaxLength(30).HasDefaultValue("synthetic");
            e.Property(x => x.TrueRole).HasMaxLength(100);
            e.HasIndex(x => x.Department);
        });

        b.Entity<Permission>(e =>
        {
            e.ToTable("Permissions");
            e.Property(x => x.Code).HasMaxLength(150);
            e.HasIndex(x => x.Code).IsUnique();
            e.Property(x => x.Application).HasMaxLength(50);
            e.Property(x => x.RiskLevel).HasDefaultValue((byte)1);
            e.ToTable(t => t.HasCheckConstraint("CK_Permissions_RiskLevel", "[RiskLevel] BETWEEN 1 AND 3"));
        });

        b.Entity<UserPermission>(e =>
        {
            e.ToTable("UserPermissions");
            e.HasKey(x => new { x.UserId, x.PermissionId });
            e.Property(x => x.GrantedAt).HasDefaultValueSql("SYSUTCDATETIME()");
            e.HasOne(x => x.User).WithMany(u => u.Permissions).HasForeignKey(x => x.UserId)
                .OnDelete(DeleteBehavior.NoAction);
            e.HasOne(x => x.Permission).WithMany().HasForeignKey(x => x.PermissionId)
                .OnDelete(DeleteBehavior.NoAction);
            e.HasIndex(x => x.PermissionId);
        });

        b.Entity<MiningRun>(e =>
        {
            e.ToTable("MiningRuns");
            e.Property(x => x.StartedAt).HasDefaultValueSql("SYSUTCDATETIME()");
            e.Property(x => x.Algorithm).HasMaxLength(50);
        });

        b.Entity<CandidateRole>(e =>
        {
            e.ToTable("CandidateRoles");
            e.Property(x => x.Name).HasMaxLength(100);
            e.HasOne(x => x.Run).WithMany(r => r.Roles).HasForeignKey(x => x.RunId)
                .OnDelete(DeleteBehavior.Cascade);
        });

        b.Entity<CandidateRolePermission>(e =>
        {
            e.ToTable("CandidateRolePermissions");
            e.HasKey(x => new { x.RoleId, x.PermissionId });
            e.HasOne<CandidateRole>().WithMany(r => r.Permissions).HasForeignKey(x => x.RoleId)
                .OnDelete(DeleteBehavior.Cascade);
            e.HasOne(x => x.Permission).WithMany().HasForeignKey(x => x.PermissionId)
                .OnDelete(DeleteBehavior.NoAction);
        });

        b.Entity<CandidateRoleMember>(e =>
        {
            e.ToTable("CandidateRoleMembers");
            e.HasKey(x => new { x.RoleId, x.UserId });
            e.HasOne<CandidateRole>().WithMany(r => r.Members).HasForeignKey(x => x.RoleId)
                .OnDelete(DeleteBehavior.Cascade);
            e.HasOne(x => x.User).WithMany().HasForeignKey(x => x.UserId)
                .OnDelete(DeleteBehavior.NoAction);
            e.HasIndex(x => x.UserId);
        });

        b.Entity<SodRule>(e =>
        {
            e.ToTable("SodRules", t =>
            {
                t.HasCheckConstraint("CK_SodRules_Distinct", "[PermissionAId] <> [PermissionBId]");
                t.HasCheckConstraint("CK_SodRules_Severity", "[Severity] IN ('low','medium','high')");
            });
            e.Property(x => x.Name).HasMaxLength(150);
            e.Property(x => x.Severity).HasMaxLength(10);
            e.HasOne(x => x.PermissionA).WithMany().HasForeignKey(x => x.PermissionAId)
                .OnDelete(DeleteBehavior.NoAction);
            e.HasOne(x => x.PermissionB).WithMany().HasForeignKey(x => x.PermissionBId)
                .OnDelete(DeleteBehavior.NoAction);
            e.HasIndex(x => new { x.PermissionAId, x.PermissionBId }).IsUnique();
        });

        b.Entity<SodViolation>(e =>
        {
            e.HasNoKey();
            e.ToView("SodViolations");
        });
    }
}
