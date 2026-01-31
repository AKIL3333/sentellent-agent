'use client'

import { useState, useRef, useEffect } from 'react'
import { signOut } from 'next-auth/react'

interface Email {
  id: string
  subject: string
  sender: string
  snippet: string
  date: string
}

interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: Date
  extractedPreferences?: Array<{ key: string; value: string; category: string }>
  actionType?: string
  data?: any
}

interface ChatInterfaceProps {
  userId: string
  userName?: string
  userImage?: string
  accessToken?: string
}

interface EmailDraft {
  to: string
  subject: string
  body: string
}

interface EventDraft {
  title: string
  date: string
  time: string
  duration: string
  description: string
}

// API URL - empty string means relative URLs (same origin via CloudFront)
const API_URL = ''

export default function ChatInterface({ userId, userName, userImage, accessToken }: ChatInterfaceProps) {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [showMemories, setShowMemories] = useState(false)
  const [memories, setMemories] = useState<Array<{ key: string; value: string; category: string }>>([])

  // Modals
  const [showEmailComposer, setShowEmailComposer] = useState(false)
  const [showEventCreator, setShowEventCreator] = useState(false)
  const [showEmailViewer, setShowEmailViewer] = useState(false)
  const [emailDraft, setEmailDraft] = useState<EmailDraft>({ to: '', subject: '', body: '' })
  const [eventDraft, setEventDraft] = useState<EventDraft>({
    title: '',
    date: new Date().toISOString().split('T')[0],
    time: '09:00',
    duration: '60',
    description: ''
  })
  const [viewingEmail, setViewingEmail] = useState<any>(null)
  const [isSending, setIsSending] = useState(false)
  const [emailsList, setEmailsList] = useState<Email[]>([])

  const messagesEndRef = useRef<HTMLDivElement>(null)
  const displayName = userName || userId.split('@')[0]

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  useEffect(() => {
    setMessages([{
      id: '1',
      role: 'assistant',
      content: `Hello ${displayName}! I'm your Chief of Staff. I can:\n\n• Check your inbox and calendar\n• Draft and send emails\n• Create calendar events\n• Remember your preferences\n\nUse the buttons below or just tell me what you need!`,
      timestamp: new Date(),
    }])
  }, [displayName])

  const fetchMemories = async () => {
    try {
      const response = await fetch(`${API_URL}/memory/${encodeURIComponent(userId)}`)
      if (response.ok) {
        const data = await response.json()
        setMemories(data.memories || [])
      }
    } catch (error) {
      console.error('Failed to fetch memories:', error)
    }
  }

  const sendMessage = async (messageText: string) => {
    if (!messageText.trim() || isLoading) return

    const userMessage: Message = {
      id: Date.now().toString(),
      role: 'user',
      content: messageText.trim(),
      timestamp: new Date(),
    }

    setMessages(prev => [...prev, userMessage])
    setInput('')
    setIsLoading(true)

    try {
      const response = await fetch(`${API_URL}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: userMessage.content,
          user_id: userId,
          access_token: accessToken,
        }),
      })

      if (!response.ok) throw new Error('Failed to get response')

      const data = await response.json()

      const assistantMessage: Message = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: data.response,
        timestamp: new Date(),
        extractedPreferences: data.extracted_preferences,
        actionType: data.action_type,
        data: data.data,
      }

      setMessages(prev => [...prev, assistantMessage])

      // Handle action types
      if (data.action_type === 'show_email_composer') {
        setEmailDraft({ to: data.data?.to || '', subject: data.data?.subject || '', body: data.data?.body || '' })
        setShowEmailComposer(true)
      } else if (data.action_type === 'show_event_creator') {
        setEventDraft({
          title: data.data?.title || '',
          date: data.data?.date || new Date().toISOString().split('T')[0],
          time: data.data?.time || '09:00',
          duration: data.data?.duration || '60',
          description: data.data?.description || '',
        })
        setShowEventCreator(true)
      } else if (data.action_type === 'inbox' && data.data?.emails) {
        setEmailsList(data.data.emails)
      }

      if (data.extracted_preferences?.length > 0) {
        fetchMemories()
      }
    } catch (error) {
      console.error('Chat error:', error)
      setMessages(prev => [...prev, {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: 'Sorry, I encountered an error. Please try again.',
        timestamp: new Date(),
      }])
    } finally {
      setIsLoading(false)
    }
  }

  const handleQuickAction = (action: string) => {
    if (action === 'draft_email') {
      setEmailDraft({ to: '', subject: '', body: '' })
      setShowEmailComposer(true)
      return
    }
    if (action === 'add_calendar') {
      setEventDraft({
        title: '',
        date: new Date().toISOString().split('T')[0],
        time: '09:00',
        duration: '60',
        description: ''
      })
      setShowEventCreator(true)
      return
    }

    const messages: Record<string, string> = {
      'check_email': "What's in my inbox?",
      'check_calendar': "What's on my calendar?",
    }
    if (messages[action]) {
      sendMessage(messages[action])
    }
  }

  const viewEmail = async (emailId: string) => {
    if (!accessToken) return

    try {
      const response = await fetch(`${API_URL}/gmail/email/${emailId}`, {
        headers: { 'Authorization': `Bearer ${accessToken}` }
      })
      if (response.ok) {
        const email = await response.json()
        setViewingEmail(email)
        setShowEmailViewer(true)
      }
    } catch (error) {
      console.error('Failed to fetch email:', error)
    }
  }

  const handleSendEmail = async () => {
    if (!emailDraft.to || !emailDraft.subject) {
      alert('Please fill in recipient and subject')
      return
    }

    setIsSending(true)
    try {
      const response = await fetch(`${API_URL}/email/send`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: userId,
          access_token: accessToken,
          to: emailDraft.to,
          subject: emailDraft.subject,
          body: emailDraft.body,
        }),
      })

      if (!response.ok) throw new Error('Failed to send email')

      setMessages(prev => [...prev, {
        id: Date.now().toString(),
        role: 'assistant',
        content: `Email sent to ${emailDraft.to}!`,
        timestamp: new Date(),
      }])

      setShowEmailComposer(false)
      setEmailDraft({ to: '', subject: '', body: '' })
    } catch (error) {
      console.error('Send email error:', error)
      alert('Failed to send email')
    } finally {
      setIsSending(false)
    }
  }

  const handleSaveDraft = async () => {
    setIsSending(true)
    try {
      const response = await fetch(`${API_URL}/email/draft`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: userId,
          access_token: accessToken,
          to: emailDraft.to,
          subject: emailDraft.subject,
          body: emailDraft.body,
        }),
      })

      if (!response.ok) throw new Error('Failed to save draft')

      setMessages(prev => [...prev, {
        id: Date.now().toString(),
        role: 'assistant',
        content: 'Draft saved to Gmail!',
        timestamp: new Date(),
      }])

      setShowEmailComposer(false)
      setEmailDraft({ to: '', subject: '', body: '' })
    } catch (error) {
      console.error('Save draft error:', error)
      alert('Failed to save draft')
    } finally {
      setIsSending(false)
    }
  }

  const handleCreateEvent = async () => {
    if (!eventDraft.title || !eventDraft.date || !eventDraft.time) {
      alert('Please fill in title, date, and time')
      return
    }

    setIsSending(true)
    try {
      const response = await fetch(`${API_URL}/calendar/event`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: userId,
          access_token: accessToken,
          title: eventDraft.title,
          date: eventDraft.date,
          time: eventDraft.time,
          duration_minutes: parseInt(eventDraft.duration),
          description: eventDraft.description,
        }),
      })

      if (!response.ok) throw new Error('Failed to create event')

      setMessages(prev => [...prev, {
        id: Date.now().toString(),
        role: 'assistant',
        content: `Event "${eventDraft.title}" created for ${eventDraft.date} at ${eventDraft.time}!`,
        timestamp: new Date(),
      }])

      setShowEventCreator(false)
      setEventDraft({ title: '', date: new Date().toISOString().split('T')[0], time: '09:00', duration: '60', description: '' })
    } catch (error) {
      console.error('Create event error:', error)
      alert('Failed to create event')
    } finally {
      setIsSending(false)
    }
  }

  return (
    <div className="flex h-screen">
      {/* Email Composer Modal */}
      {showEmailComposer && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-xl shadow-2xl w-full max-w-2xl mx-4">
            <div className="bg-gray-100 px-6 py-4 border-b flex justify-between items-center">
              <h3 className="text-lg font-semibold">Compose Email</h3>
              <button onClick={() => setShowEmailComposer(false)} className="text-gray-500 hover:text-gray-700 text-2xl">×</button>
            </div>
            <div className="p-6 space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">To</label>
                <input
                  type="email"
                  value={emailDraft.to}
                  onChange={(e) => setEmailDraft({ ...emailDraft, to: e.target.value })}
                  placeholder="recipient@example.com"
                  className="w-full px-4 py-2 border rounded-lg focus:ring-2 focus:ring-blue-500 outline-none"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Subject</label>
                <input
                  type="text"
                  value={emailDraft.subject}
                  onChange={(e) => setEmailDraft({ ...emailDraft, subject: e.target.value })}
                  placeholder="Email subject"
                  className="w-full px-4 py-2 border rounded-lg focus:ring-2 focus:ring-blue-500 outline-none"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Message</label>
                <textarea
                  value={emailDraft.body}
                  onChange={(e) => setEmailDraft({ ...emailDraft, body: e.target.value })}
                  placeholder="Write your email..."
                  rows={8}
                  className="w-full px-4 py-2 border rounded-lg focus:ring-2 focus:ring-blue-500 outline-none resize-none"
                />
              </div>
            </div>
            <div className="bg-gray-50 px-6 py-4 border-t flex justify-end gap-3">
              <button onClick={handleSaveDraft} disabled={isSending} className="px-4 py-2 border rounded-lg hover:bg-gray-50 disabled:opacity-50">
                Save Draft
              </button>
              <button
                onClick={handleSendEmail}
                disabled={isSending || !emailDraft.to || !emailDraft.subject}
                className="px-6 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-300"
              >
                {isSending ? 'Sending...' : 'Send'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Event Creator Modal */}
      {showEventCreator && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-xl shadow-2xl w-full max-w-lg mx-4">
            <div className="bg-gray-100 px-6 py-4 border-b flex justify-between items-center">
              <h3 className="text-lg font-semibold">Create Calendar Event</h3>
              <button onClick={() => setShowEventCreator(false)} className="text-gray-500 hover:text-gray-700 text-2xl">×</button>
            </div>
            <div className="p-6 space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Event Title</label>
                <input
                  type="text"
                  value={eventDraft.title}
                  onChange={(e) => setEventDraft({ ...eventDraft, title: e.target.value })}
                  placeholder="Meeting with team"
                  className="w-full px-4 py-2 border rounded-lg focus:ring-2 focus:ring-blue-500 outline-none"
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Date</label>
                  <input
                    type="date"
                    value={eventDraft.date}
                    onChange={(e) => setEventDraft({ ...eventDraft, date: e.target.value })}
                    className="w-full px-4 py-2 border rounded-lg focus:ring-2 focus:ring-blue-500 outline-none"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Time</label>
                  <input
                    type="time"
                    value={eventDraft.time}
                    onChange={(e) => setEventDraft({ ...eventDraft, time: e.target.value })}
                    className="w-full px-4 py-2 border rounded-lg focus:ring-2 focus:ring-blue-500 outline-none"
                  />
                </div>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Duration</label>
                <select
                  value={eventDraft.duration}
                  onChange={(e) => setEventDraft({ ...eventDraft, duration: e.target.value })}
                  className="w-full px-4 py-2 border rounded-lg focus:ring-2 focus:ring-blue-500 outline-none"
                >
                  <option value="15">15 minutes</option>
                  <option value="30">30 minutes</option>
                  <option value="60">1 hour</option>
                  <option value="90">1.5 hours</option>
                  <option value="120">2 hours</option>
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Description</label>
                <textarea
                  value={eventDraft.description}
                  onChange={(e) => setEventDraft({ ...eventDraft, description: e.target.value })}
                  placeholder="Event details..."
                  rows={3}
                  className="w-full px-4 py-2 border rounded-lg focus:ring-2 focus:ring-blue-500 outline-none resize-none"
                />
              </div>
            </div>
            <div className="bg-gray-50 px-6 py-4 border-t flex justify-end gap-3">
              <button onClick={() => setShowEventCreator(false)} className="px-4 py-2 border rounded-lg hover:bg-gray-50">Cancel</button>
              <button
                onClick={handleCreateEvent}
                disabled={isSending || !eventDraft.title || !eventDraft.date}
                className="px-6 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-300"
              >
                {isSending ? 'Creating...' : 'Create Event'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Email Viewer Modal */}
      {showEmailViewer && viewingEmail && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-xl shadow-2xl w-full max-w-3xl mx-4 max-h-[80vh] overflow-hidden flex flex-col">
            <div className="bg-gray-100 px-6 py-4 border-b flex justify-between items-center">
              <h3 className="text-lg font-semibold truncate">{viewingEmail.subject}</h3>
              <button onClick={() => setShowEmailViewer(false)} className="text-gray-500 hover:text-gray-700 text-2xl">×</button>
            </div>
            <div className="p-6 overflow-y-auto flex-1">
              <div className="mb-4 text-sm text-gray-600">
                <p><strong>From:</strong> {viewingEmail.sender}</p>
                <p><strong>To:</strong> {viewingEmail.to}</p>
                <p><strong>Date:</strong> {viewingEmail.date}</p>
              </div>
              <div className="border-t pt-4 whitespace-pre-wrap">{viewingEmail.body}</div>
            </div>
            <div className="bg-gray-50 px-6 py-4 border-t flex justify-end gap-3">
              <button
                onClick={() => {
                  setShowEmailViewer(false)
                  setEmailDraft({ to: viewingEmail.sender, subject: `Re: ${viewingEmail.subject}`, body: '' })
                  setShowEmailComposer(true)
                }}
                className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700"
              >
                Reply
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Sidebar */}
      <div className="w-64 bg-gray-900 text-white p-4 flex flex-col">
        <div className="mb-8">
          <h1 className="text-xl font-bold">Sentellent Agent</h1>
          <p className="text-gray-400 text-sm">Chief of Staff</p>
        </div>

        <div className="flex-1">
          <button
            onClick={() => { if (!showMemories) fetchMemories(); setShowMemories(!showMemories) }}
            className="w-full text-left px-4 py-2 rounded-lg hover:bg-gray-800 transition flex items-center gap-2"
          >
            <span>📝</span> My Memories
          </button>

          {showMemories && (
            <div className="mt-4 p-3 bg-gray-800 rounded-lg max-h-64 overflow-y-auto">
              {memories.length === 0 ? (
                <p className="text-gray-500 text-sm">No memories yet</p>
              ) : (
                <ul className="space-y-2">
                  {memories.map((m, i) => (
                    <li key={i} className="text-sm text-gray-300 bg-gray-700 p-2 rounded">
                      <span className="font-medium text-blue-400">{m.key.replace('user_', '')}:</span> {m.value}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {/* Email list if available */}
          {emailsList.length > 0 && (
            <div className="mt-4 p-3 bg-gray-800 rounded-lg max-h-64 overflow-y-auto">
              <h3 className="text-sm font-medium text-gray-300 mb-2">Recent Emails</h3>
              <ul className="space-y-2">
                {emailsList.slice(0, 5).map((email) => (
                  <li
                    key={email.id}
                    onClick={() => viewEmail(email.id)}
                    className="text-sm text-gray-300 bg-gray-700 p-2 rounded cursor-pointer hover:bg-gray-600"
                  >
                    <p className="font-medium truncate">{email.subject}</p>
                    <p className="text-xs text-gray-400 truncate">{email.sender}</p>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="mt-4 p-3 bg-gray-800 rounded-lg">
            <h3 className="text-sm font-medium text-gray-300 mb-2">Google Connected</h3>
            <div className="space-y-1">
              <div className="flex items-center gap-2 text-green-400 text-sm">
                <span className="w-2 h-2 bg-green-400 rounded-full"></span> Gmail
              </div>
              <div className="flex items-center gap-2 text-green-400 text-sm">
                <span className="w-2 h-2 bg-green-400 rounded-full"></span> Calendar
              </div>
            </div>
          </div>
        </div>

        <div className="border-t border-gray-700 pt-4">
          <div className="flex items-center gap-3 mb-4">
            {userImage ? (
              <img src={userImage} alt={displayName} className="w-10 h-10 rounded-full" />
            ) : (
              <div className="w-10 h-10 bg-blue-600 rounded-full flex items-center justify-center">
                {displayName.charAt(0).toUpperCase()}
              </div>
            )}
            <div className="overflow-hidden">
              <p className="font-medium truncate">{displayName}</p>
              <p className="text-gray-400 text-xs truncate">{userId}</p>
            </div>
          </div>
          <button onClick={() => signOut({ callbackUrl: '/' })} className="w-full text-left px-4 py-2 text-gray-400 hover:text-white hover:bg-gray-800 rounded-lg">
            Sign out
          </button>
        </div>
      </div>

      {/* Main Chat Area */}
      <div className="flex-1 flex flex-col bg-white">
        <div className="border-b px-6 py-4">
          <h2 className="text-lg font-semibold text-gray-800">Chat</h2>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          {messages.map((message) => (
            <div key={message.id} className={`flex ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              <div className={`max-w-2xl px-4 py-3 rounded-2xl ${message.role === 'user' ? 'bg-blue-600 text-white' : 'bg-gray-100 text-gray-800'}`}>
                <p className="whitespace-pre-wrap">{message.content}</p>
                {message.extractedPreferences && message.extractedPreferences.length > 0 && (
                  <div className="mt-2 pt-2 border-t border-gray-300">
                    <p className="text-xs text-gray-600">Learned: {message.extractedPreferences.map(p => p.value).join(', ')}</p>
                  </div>
                )}
              </div>
            </div>
          ))}
          {isLoading && (
            <div className="flex justify-start">
              <div className="bg-gray-100 px-4 py-3 rounded-2xl">
                <div className="flex space-x-2">
                  <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce"></div>
                  <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0.2s' }}></div>
                  <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0.4s' }}></div>
                </div>
              </div>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Quick Actions */}
        <div className="px-6 pb-3 border-t pt-3 bg-gray-50">
          <div className="flex flex-wrap gap-2 justify-center">
            <button onClick={() => handleQuickAction('check_email')} className="inline-flex items-center gap-2 px-4 py-2 bg-white border hover:bg-blue-50 hover:border-blue-300 rounded-full text-sm shadow-sm">
              📧 Check Inbox
            </button>
            <button onClick={() => handleQuickAction('check_calendar')} className="inline-flex items-center gap-2 px-4 py-2 bg-white border hover:bg-blue-50 hover:border-blue-300 rounded-full text-sm shadow-sm">
              📅 Check Calendar
            </button>
            <button onClick={() => handleQuickAction('draft_email')} className="inline-flex items-center gap-2 px-4 py-2 bg-white border hover:bg-blue-50 hover:border-blue-300 rounded-full text-sm shadow-sm">
              ✍️ Draft Email
            </button>
            <button onClick={() => handleQuickAction('add_calendar')} className="inline-flex items-center gap-2 px-4 py-2 bg-white border hover:bg-blue-50 hover:border-blue-300 rounded-full text-sm shadow-sm">
              ➕ Add Event
            </button>
          </div>
        </div>

        {/* Input */}
        <div className="border-t p-4 bg-white">
          <form onSubmit={(e) => { e.preventDefault(); sendMessage(input) }} className="flex gap-4">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Type a message or tell me your preferences..."
              className="flex-1 px-4 py-3 border rounded-xl focus:ring-2 focus:ring-blue-500 outline-none"
              disabled={isLoading}
            />
            <button
              type="submit"
              disabled={!input.trim() || isLoading}
              className="px-6 py-3 bg-blue-600 text-white rounded-xl font-medium hover:bg-blue-700 disabled:bg-gray-300"
            >
              Send
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
