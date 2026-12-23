// Runs before every page. Keeps the login fresh and sends
// logged-out visitors to /login (and logged-in ones away from it).
// /auth/callback is open to everyone: it is where the email link lands.
import { createServerClient } from '@supabase/ssr'
import { NextResponse, type NextRequest } from 'next/server'

export async function proxy(request: NextRequest) {
  let response = NextResponse.next({ request })

  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!,
    {
      cookies: {
        getAll() {
          return request.cookies.getAll()
        },
        setAll(cookiesToSet, headers) {
          cookiesToSet.forEach(({ name, value }) => request.cookies.set(name, value))
          response = NextResponse.next({ request })
          cookiesToSet.forEach(({ name, value, options }) =>
            response.cookies.set(name, value, options)
          )
          Object.entries(headers ?? {}).forEach(([key, value]) =>
            response.headers.set(key, value)
          )
        },
      },
    }
  )

  const { data } = await supabase.auth.getUser()
  const onLogin = request.nextUrl.pathname.startsWith('/login')
  if (request.nextUrl.pathname.startsWith('/auth/callback')) return response

  if (!data.user && !onLogin) {
    return NextResponse.redirect(new URL('/login', request.url))
  }
  if (data.user && onLogin) {
    return NextResponse.redirect(new URL('/', request.url))
  }
  return response
}

export const config = {
  matcher: ['/((?!_next/static|_next/image|favicon.ico).*)'],
}
