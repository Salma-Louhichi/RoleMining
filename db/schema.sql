-- Readable copy of the schema. Generated from the EF Core migrations, which own it:
--   cd api && dotnet ef migrations script --project src/RoleMiner.Api -o ../db/schema.sql

IF OBJECT_ID(N'[__EFMigrationsHistory]') IS NULL
BEGIN
    CREATE TABLE [__EFMigrationsHistory] (
        [MigrationId] nvarchar(150) NOT NULL,
        [ProductVersion] nvarchar(32) NOT NULL,
        CONSTRAINT [PK___EFMigrationsHistory] PRIMARY KEY ([MigrationId])
    );
END;
GO

BEGIN TRANSACTION;
CREATE TABLE [MiningRuns] (
    [Id] int NOT NULL IDENTITY,
    [StartedAt] datetime2 NOT NULL DEFAULT (SYSUTCDATETIME()),
    [Algorithm] nvarchar(50) NOT NULL,
    [ParamsJson] nvarchar(max) NOT NULL,
    [RoleCount] int NOT NULL,
    [Silhouette] float NOT NULL,
    [Coverage] float NOT NULL,
    [DirectGrants] int NOT NULL,
    [Ari] float NULL,
    CONSTRAINT [PK_MiningRuns] PRIMARY KEY ([Id])
);

CREATE TABLE [Permissions] (
    [Id] int NOT NULL IDENTITY,
    [Code] nvarchar(150) NOT NULL,
    [Application] nvarchar(50) NOT NULL,
    [RiskLevel] tinyint NOT NULL DEFAULT CAST(1 AS tinyint),
    CONSTRAINT [PK_Permissions] PRIMARY KEY ([Id]),
    CONSTRAINT [CK_Permissions_RiskLevel] CHECK ([RiskLevel] BETWEEN 1 AND 3)
);

CREATE TABLE [Users] (
    [Id] int NOT NULL IDENTITY,
    [Username] nvarchar(100) NOT NULL,
    [Department] nvarchar(100) NOT NULL,
    [JobTitle] nvarchar(100) NOT NULL,
    [Source] nvarchar(30) NOT NULL DEFAULT N'synthetic',
    [TrueRole] nvarchar(100) NULL,
    CONSTRAINT [PK_Users] PRIMARY KEY ([Id])
);

CREATE TABLE [CandidateRoles] (
    [Id] int NOT NULL IDENTITY,
    [RunId] int NOT NULL,
    [Name] nvarchar(100) NOT NULL,
    [MemberCount] int NOT NULL,
    CONSTRAINT [PK_CandidateRoles] PRIMARY KEY ([Id]),
    CONSTRAINT [FK_CandidateRoles_MiningRuns_RunId] FOREIGN KEY ([RunId]) REFERENCES [MiningRuns] ([Id]) ON DELETE CASCADE
);

CREATE TABLE [SodRules] (
    [Id] int NOT NULL IDENTITY,
    [Name] nvarchar(150) NOT NULL,
    [PermissionAId] int NOT NULL,
    [PermissionBId] int NOT NULL,
    [Severity] nvarchar(10) NOT NULL,
    CONSTRAINT [PK_SodRules] PRIMARY KEY ([Id]),
    CONSTRAINT [CK_SodRules_Distinct] CHECK ([PermissionAId] <> [PermissionBId]),
    CONSTRAINT [CK_SodRules_Severity] CHECK ([Severity] IN ('low','medium','high')),
    CONSTRAINT [FK_SodRules_Permissions_PermissionAId] FOREIGN KEY ([PermissionAId]) REFERENCES [Permissions] ([Id]),
    CONSTRAINT [FK_SodRules_Permissions_PermissionBId] FOREIGN KEY ([PermissionBId]) REFERENCES [Permissions] ([Id])
);

CREATE TABLE [UserPermissions] (
    [UserId] int NOT NULL,
    [PermissionId] int NOT NULL,
    [GrantedAt] datetime2 NOT NULL DEFAULT (SYSUTCDATETIME()),
    CONSTRAINT [PK_UserPermissions] PRIMARY KEY ([UserId], [PermissionId]),
    CONSTRAINT [FK_UserPermissions_Permissions_PermissionId] FOREIGN KEY ([PermissionId]) REFERENCES [Permissions] ([Id]),
    CONSTRAINT [FK_UserPermissions_Users_UserId] FOREIGN KEY ([UserId]) REFERENCES [Users] ([Id])
);

CREATE TABLE [CandidateRoleMembers] (
    [RoleId] int NOT NULL,
    [UserId] int NOT NULL,
    CONSTRAINT [PK_CandidateRoleMembers] PRIMARY KEY ([RoleId], [UserId]),
    CONSTRAINT [FK_CandidateRoleMembers_CandidateRoles_RoleId] FOREIGN KEY ([RoleId]) REFERENCES [CandidateRoles] ([Id]) ON DELETE CASCADE,
    CONSTRAINT [FK_CandidateRoleMembers_Users_UserId] FOREIGN KEY ([UserId]) REFERENCES [Users] ([Id])
);

CREATE TABLE [CandidateRolePermissions] (
    [RoleId] int NOT NULL,
    [PermissionId] int NOT NULL,
    [Support] float NOT NULL,
    CONSTRAINT [PK_CandidateRolePermissions] PRIMARY KEY ([RoleId], [PermissionId]),
    CONSTRAINT [FK_CandidateRolePermissions_CandidateRoles_RoleId] FOREIGN KEY ([RoleId]) REFERENCES [CandidateRoles] ([Id]) ON DELETE CASCADE,
    CONSTRAINT [FK_CandidateRolePermissions_Permissions_PermissionId] FOREIGN KEY ([PermissionId]) REFERENCES [Permissions] ([Id])
);

CREATE INDEX [IX_CandidateRoleMembers_UserId] ON [CandidateRoleMembers] ([UserId]);

CREATE INDEX [IX_CandidateRolePermissions_PermissionId] ON [CandidateRolePermissions] ([PermissionId]);

CREATE INDEX [IX_CandidateRoles_RunId] ON [CandidateRoles] ([RunId]);

CREATE UNIQUE INDEX [IX_Permissions_Code] ON [Permissions] ([Code]);

CREATE UNIQUE INDEX [IX_SodRules_PermissionAId_PermissionBId] ON [SodRules] ([PermissionAId], [PermissionBId]);

CREATE INDEX [IX_SodRules_PermissionBId] ON [SodRules] ([PermissionBId]);

CREATE INDEX [IX_UserPermissions_PermissionId] ON [UserPermissions] ([PermissionId]);

CREATE INDEX [IX_Users_Department] ON [Users] ([Department]);

CREATE UNIQUE INDEX [IX_Users_Username] ON [Users] ([Username]);

CREATE VIEW SodViolations AS
SELECT r.Id AS RuleId, r.Name AS RuleName, r.Severity, a.UserId
FROM SodRules r
JOIN UserPermissions a ON a.PermissionId = r.PermissionAId
JOIN UserPermissions b ON b.PermissionId = r.PermissionBId AND b.UserId = a.UserId;

INSERT INTO [__EFMigrationsHistory] ([MigrationId], [ProductVersion])
VALUES (N'20261216215938_InitialSchema', N'10.0.16');

COMMIT;
GO

