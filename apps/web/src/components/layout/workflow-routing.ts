type WorkspaceAliases = Record<string, string>;

const dataWorkspaceAliases: WorkspaceAliases = { items: "products" };
const dataWorkspaces = new Set(["products", "sources", "runs", "quality", "snapshots"]);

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
  const normalizedWorkspace = normalizeWorkspace(workspace, dataWorkspaceAliases);
  const activeWorkspace =
    normalizedWorkspace && dataWorkspaces.has(normalizedWorkspace) ? normalizedWorkspace : null;

  return {
    initialProductCode: activeWorkspace === "products" ? segments[2] ?? null : null,
    initialProviderCode: activeWorkspace === "sources" ? segments[2] ?? null : null,
    workspace: activeWorkspace,
  };
}
