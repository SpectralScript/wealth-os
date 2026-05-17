const DEFAULT_AUTHENTICATED_PATH = "/dashboard";

export function getLoginRedirectPath(pathname: string, searchParams = "") {
  const nextPath = pathname.startsWith("/") ? pathname : DEFAULT_AUTHENTICATED_PATH;
  const nextPathWithSearch = searchParams ? `${nextPath}?${searchParams}` : nextPath;
  return `/login?next=${encodeURIComponent(nextPathWithSearch)}`;
}

export function getPostLoginPath(nextPath: string | null | undefined) {
  if (!nextPath || !nextPath.startsWith("/") || nextPath.startsWith("//")) {
    return DEFAULT_AUTHENTICATED_PATH;
  }
  return nextPath;
}
