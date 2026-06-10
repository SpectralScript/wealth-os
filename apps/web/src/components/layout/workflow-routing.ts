type WorkspaceAliases = Record<string, string>;

const dataWorkspaces = new Set(["items", "sources", "runs"]);

export function workspaceFromPath(pathname: string, basePath: string) {
  const segments = pathname.split("/").filter(Boolean);
  return segments[0] === basePath ? segments[1] ?? null : null;
}

export function normalizeWorkspace<T extends string>(
  workspace: string | null,
  aliases: WorkspaceAliases = {},
): T | string | null {
  return workspace ? aliases[workspace] ?? workspace : workspace;
}

export function getWorkflowWorkspace<T extends string>(
  pathname: string,
  basePath: string,
  aliases: WorkspaceAliases = {},
): T | string | null {
  return normalizeWorkspace<T>(workspaceFromPath(pathname, basePath), aliases);
}

export function getDataWorkflowPathState(pathname: string) {
  const segments = pathname.split("/").filter(Boolean);
  const workspace = segments[0] === "data" ? segments[1] ?? null : null;
  const activeWorkspace = workspace && dataWorkspaces.has(workspace) ? workspace : null;

  return {
    initialItemCode: activeWorkspace === "items" ? segments[2] ?? null : null,
    initialProviderCode: activeWorkspace === "sources" ? segments[2] ?? null : null,
    workspace: activeWorkspace,
  };
}
