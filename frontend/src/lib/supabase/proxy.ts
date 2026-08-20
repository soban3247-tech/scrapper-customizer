import { createServerClient } from "@supabase/ssr";
import { NextRequest, NextResponse } from "next/server";

import { getPublicSupabaseConfig } from "./config";

export async function updateSession(request: NextRequest) {
  const config = getPublicSupabaseConfig();
  if (!config) return NextResponse.next({ request });

  let response = NextResponse.next({ request });
  const supabase = createServerClient(config.url, config.publishableKey, {
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll: (cookiesToSet) => {
        cookiesToSet.forEach(({ name, value }) =>
          request.cookies.set(name, value),
        );
        response = NextResponse.next({ request });
        cookiesToSet.forEach(({ name, value, options }) =>
          response.cookies.set(name, value, options),
        );
      },
    },
  });

  const {
    data: { user },
  } = await supabase.auth.getUser();
  const path = request.nextUrl.pathname;

  if (!user && path.startsWith("/workspace")) {
    const destination = request.nextUrl.clone();
    destination.pathname = "/auth/sign-in";
    destination.searchParams.set("next", path);
    return NextResponse.redirect(destination);
  }
  if (user && path.startsWith("/auth/")) {
    const destination = request.nextUrl.clone();
    destination.pathname = "/workspace";
    destination.search = "";
    return NextResponse.redirect(destination);
  }
  return response;
}
