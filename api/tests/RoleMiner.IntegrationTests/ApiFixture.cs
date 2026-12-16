using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Data.SqlClient;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using RoleMiner.Api.Data;
using RoleMiner.Api.Domain;
using Testcontainers.MsSql;

namespace RoleMiner.IntegrationTests;

/// <summary>One real SQL Server container (Testcontainers) and one API instance for the whole test run.
/// The API applies the EF Core migrations on startup, exactly as in docker compose.</summary>
public sealed class ApiFixture : IAsyncLifetime
{
    private readonly MsSqlContainer _sql = new MsSqlBuilder("mcr.microsoft.com/mssql/server:2022-latest").Build();
    private WebApplicationFactory<Program> _factory = null!;

    public HttpClient Client { get; private set; } = null!;

    public async Task InitializeAsync()
    {
        await _sql.StartAsync();
        var connectionString = new SqlConnectionStringBuilder(_sql.GetConnectionString())
        {
            InitialCatalog = "RoleMinerTests",
        }.ConnectionString;

        _factory = new WebApplicationFactory<Program>().WithWebHostBuilder(b =>
        {
            b.UseSetting("ConnectionStrings:Default", connectionString);
            b.UseSetting("Database:MigrateOnStartup", "true");
        });
        Client = _factory.CreateClient();
    }

    public async Task DisposeAsync()
    {
        Client.Dispose();
        await _factory.DisposeAsync();
        await _sql.DisposeAsync();
    }

    public async Task<T> WithDbAsync<T>(Func<AppDbContext, Task<T>> action)
    {
        using var scope = _factory.Services.CreateScope();
        return await action(scope.ServiceProvider.GetRequiredService<AppDbContext>());
    }

    /// <summary>Wipes every table and loads a small, known dataset.</summary>
    public Task<Seed> ResetAsync() => WithDbAsync(async db =>
    {
        foreach (var table in new[] { "CandidateRoleMembers", "CandidateRolePermissions", "CandidateRoles",
                     "MiningRuns", "SodRules", "UserPermissions", "Users", "Permissions" })
#pragma warning disable EF1002 // table names are the constants above, not user input
            await db.Database.ExecuteSqlRawAsync($"DELETE FROM [{table}]");
#pragma warning restore EF1002

        Permission P(string code, byte risk) => new() { Code = code, Application = code.Split('.')[0], RiskLevel = risk };
        var vendorCreate = P("ERP.vendor.create", 3);
        var paymentCreate = P("ERP.payment.create", 3);
        var paymentApprove = P("ERP.payment.approve", 3);
        var glRead = P("ERP.gl.read", 1);
        var dealClose = P("CRM.deal.close", 2);
        var discountApprove = P("CRM.discount.approve", 3);
        db.Permissions.AddRange(vendorCreate, paymentCreate, paymentApprove, glRead, dealClose, discountApprove);

        User U(string name, string dept, string title, params Permission[] perms)
        {
            var user = new User { Username = name, Department = dept, JobTitle = title };
            user.Permissions.AddRange(perms.Select(p => new UserPermission { Permission = p }));
            return user;
        }
        var clerk = U("clerk1", "Finance", "AP Clerk", glRead, vendorCreate, paymentCreate);
        var clerk2 = U("clerk2", "Finance", "AP Clerk", glRead, vendorCreate, paymentCreate, paymentApprove); // toxic
        var manager = U("manager1", "Finance", "Finance Manager", glRead, paymentApprove);
        var sales = U("sales1", "Sales", "Sales Rep", dealClose);
        db.Users.AddRange(clerk, clerk2, manager, sales);

        var vendorRule = new SodRule { Name = "Create vendor vs approve payment", PermissionA = vendorCreate,
            PermissionB = paymentApprove, Severity = "high" };
        var paymentRule = new SodRule { Name = "Create payment vs approve payment", PermissionA = paymentCreate,
            PermissionB = paymentApprove, Severity = "high" };
        db.SodRules.AddRange(vendorRule, paymentRule);
        await db.SaveChangesAsync();

        var run = new MiningRun { Algorithm = "agglomerative-jaccard", ParamsJson = "{\"k\":2}", RoleCount = 2,
            Silhouette = 0.8, Coverage = 0.9, DirectGrants = 1, Ari = 1.0 };
        db.MiningRuns.Add(run);
        await db.SaveChangesAsync();
        var clerkRole = new CandidateRole { RunId = run.Id, Name = "AP Clerk (role 1)", MemberCount = 2 };
        clerkRole.Permissions.AddRange([
            new CandidateRolePermission { PermissionId = glRead.Id, Support = 1.0 },
            new CandidateRolePermission { PermissionId = vendorCreate.Id, Support = 1.0 },
            new CandidateRolePermission { PermissionId = paymentCreate.Id, Support = 1.0 }]);
        clerkRole.Members.AddRange([new CandidateRoleMember { UserId = clerk.Id }, new CandidateRoleMember { UserId = clerk2.Id }]);
        // a deliberately toxic proposed role, to check the API flags it
        var toxicRole = new CandidateRole { RunId = run.Id, Name = "Finance Manager (role 2)", MemberCount = 1 };
        toxicRole.Permissions.AddRange([
            new CandidateRolePermission { PermissionId = paymentApprove.Id, Support = 1.0 },
            new CandidateRolePermission { PermissionId = paymentCreate.Id, Support = 0.8 }]);
        toxicRole.Members.Add(new CandidateRoleMember { UserId = manager.Id });
        db.CandidateRoles.AddRange(clerkRole, toxicRole);
        await db.SaveChangesAsync();

        return new Seed(clerk.Id, clerk2.Id, manager.Id, sales.Id, vendorCreate.Id, paymentCreate.Id, paymentApprove.Id,
            glRead.Id, dealClose.Id, discountApprove.Id, vendorRule.Id, paymentRule.Id, run.Id, clerkRole.Id, toxicRole.Id);
    });
}

public sealed record Seed(int Clerk, int Clerk2, int Manager, int Sales, int VendorCreate, int PaymentCreate,
    int PaymentApprove, int GlRead, int DealClose, int DiscountApprove, int VendorRule, int PaymentRule, int RunId,
    int ClerkRole, int ToxicRole);

[CollectionDefinition(Name)]
public sealed class ApiCollection : ICollectionFixture<ApiFixture>
{
    public const string Name = "api";
}
