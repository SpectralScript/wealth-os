const DEFAULT_AUTHENTICATED_PATH = "/dashboard";

export function getLoginRedirectPath(pathname: string) {
  const nextPath = pathname.startsWith("/") ? pathname : DEFAULT_AUTHENTICATED_PATH;
  return `/login?next=${encodeURIComponent(nextPath)}`;
}

export function getPostLoginPath(nextPath: string | null | undefined) {
  if (!nextPath || !nextPath.startsWith("/") || nextPath.startsWith("//")) {
    return DEFAULT_AUTHENTICATED_PATH;
  }
  return nextPath;
}
