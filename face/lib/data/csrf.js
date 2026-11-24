function hostOf(request) {
  return request.headers.get("host") || new URL(request.url).host;
}

function matchesRequest(request, absoluteUrl) {
  try {
    const parsed = new URL(absoluteUrl);
    const incoming = new URL(request.url);
    return parsed.protocol === incoming.protocol && parsed.host === hostOf(request);
  } catch {
    return false;
  }
}

export function sameOrigin(request) {
  const origin = request.headers.get("origin");
  if (origin) return matchesRequest(request, origin);
  const referer = request.headers.get("referer");
  if (referer) return matchesRequest(request, referer);
  return process.env.NODE_ENV !== "production";
}
