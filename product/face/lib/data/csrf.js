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
  if (origin && origin !== "null") return matchesRequest(request, origin);
  // A page sent with Referrer-Policy: no-referrer (the invite pages keep the token out of referrers) makes the
  // browser send `Origin: null` on its own form posts. Fetch Metadata still says where the request came from.
  const site = request.headers.get("sec-fetch-site");
  if (site) return site === "same-origin";
  if (origin === "null") return false;
  const referer = request.headers.get("referer");
  if (referer) return matchesRequest(request, referer);
  return process.env.NODE_ENV !== "production";
}
