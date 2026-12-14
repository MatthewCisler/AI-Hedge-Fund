import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE } from "@/lib/api";
import { BACKEND_API_BASE_URL } from "@/lib/backend-url";

export async function POST(request: NextRequest) {
  const origin = request.headers.get("origin");
  if (origin && new URL(origin).host !== request.headers.get("host"))
    return NextResponse.json({ detail: "Cross-origin request rejected." }, { status: 403 });
  const body = await request.json().catch(() => null);
  if (!body) return NextResponse.json({ detail: "Invalid authentication request." }, { status: 400 });
  const action = body.action === "register" ? "register" : "login";
  try {
    const response = await fetch(`${BACKEND_API_BASE_URL}/auth/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body.payload),
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    });
    const data = await response.json().catch(() => ({ detail: "Authentication service returned an invalid response." }));
    const browserPayload = response.ok && data.access_token ? { status: "authenticated" } : { detail: data.detail ?? "Authentication failed." };
    const nextResponse = NextResponse.json(browserPayload, { status: response.status });
    if (response.ok && data.access_token) {
      nextResponse.cookies.set(SESSION_COOKIE, data.access_token, {
        httpOnly: true,
        sameSite: "lax",
        secure: process.env.SESSION_COOKIE_SECURE !== "false",
        path: "/",
        maxAge: 60 * 60 * 24,
      });
    }
    return nextResponse;
  } catch {
    return NextResponse.json(
      { detail: "The authentication service is unavailable. Check that the backend is running and try again." },
      { status: 503 },
    );
  }
}

export async function DELETE() {
  const response = NextResponse.json({ status: "logged_out" });
  response.cookies.set(SESSION_COOKIE, "", { httpOnly: true, path: "/", maxAge: 0 });
  return response;
}
