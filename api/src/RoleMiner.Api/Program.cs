using Microsoft.EntityFrameworkCore;
using RoleMiner.Api.Data;

var builder = WebApplication.CreateBuilder(args);

// The connection string comes from configuration (appsettings / env var ConnectionStrings__Default),
// resolved lazily so tests can point the app at their own container.
builder.Services.AddDbContext<AppDbContext>((sp, options) =>
{
    var connectionString = sp.GetRequiredService<IConfiguration>().GetConnectionString("Default")
        ?? throw new InvalidOperationException("ConnectionStrings:Default is not configured.");
    options.UseSqlServer(connectionString, sql => sql.EnableRetryOnFailure(maxRetryCount: 5));
});
builder.Services.AddProblemDetails();
// malformed JSON bodies are a 400 ProblemDetails, also in Development (where the default is to throw)
builder.Services.Configure<RouteHandlerOptions>(o => o.ThrowOnBadRequest = false);
builder.Services.AddHealthChecks().AddDbContextCheck<AppDbContext>("database");

var app = builder.Build();

if (app.Configuration.GetValue<bool>("Database:MigrateOnStartup"))
{
    using var scope = app.Services.CreateScope();
    await scope.ServiceProvider.GetRequiredService<AppDbContext>().Database.MigrateAsync();
}

app.UseExceptionHandler();
app.UseStatusCodePages();

app.MapHealthChecks("/health");


app.Run();

public partial class Program;
