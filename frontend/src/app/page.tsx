'use client'

import { useSession, signIn } from 'next-auth/react'
import { useEffect } from 'react'
import ChatInterface from '@/components/ChatInterface'
import LoginPage from '@/components/LoginPage'

export default function Home() {
  const { data: session, status } = useSession()

  // Handle token refresh errors by prompting re-login
  useEffect(() => {
    if (session?.error === 'RefreshAccessTokenError') {
      // Token refresh failed, sign in again
      signIn('google')
    }
  }, [session?.error])

  if (status === 'loading') {
    return (
      <main className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center">
          <div className="w-8 h-8 border-4 border-blue-600 border-t-transparent rounded-full animate-spin mx-auto mb-4"></div>
          <p className="text-gray-600">Loading...</p>
        </div>
      </main>
    )
  }

  return (
    <main className="min-h-screen bg-gray-50">
      {!session ? (
        <LoginPage />
      ) : (
        <ChatInterface
          userId={session.user?.email || session.user?.id || 'user'}
          userName={session.user?.name || 'User'}
          userImage={session.user?.image || undefined}
          accessToken={session.accessToken}
        />
      )}
    </main>
  )
}
