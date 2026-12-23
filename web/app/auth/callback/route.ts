// Where the sign-in link from the email lands.
// Supabase adds ?code=... to the link. We swap that code for a login
// (saved in cookies), then send the user to / which picks their next step.
// If anything fails, back to /login with an error message.
import { createServerClient } from '@supabase/ssr'
import { NextResponse, type NextRequest } from 'next/server'

export async function GET(request: NextRequest) {
  const code = request.nextUrl.searchParams.get('code')
  const failed = NextResponse.redirect(new URL('/login?error=link', request.url))
  if (!code) return failed

  const response = NextResponse.redirect(new URL('/', request.url))
  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!,
    {
      cookies: {
        getAll() {
          return request.cookies.getAll()
        },
        setAll(cookiesToSet, headers) {
          cookiesToSet.forEach(({ name, value, options }) => response.cookies.set(name, value, options))
          Object.entries(headers ?? {}).forEach(([key, value]) => response.headers.set(key, value))
        },
      },
    }
  )

  const { error } = await supabase.auth.exchangeCodeForSession(code)
  return error ? failed : response
}
