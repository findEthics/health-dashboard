import { useState } from 'react'
import { createElement } from 'react'

export function useToast() {
  const [toast, setToast] = useState<{ message: string; error?: boolean } | null>(null)

  const showToast = (message: string, error = false) => {
    setToast({ message, error })
    setTimeout(() => setToast(null), 4000)
  }

  const Toast = toast
    ? createElement(
        'div',
        {
          className: `fixed bottom-6 right-6 px-4 py-3 rounded-lg text-sm font-medium shadow-lg z-50 ${
            toast.error ? 'bg-red-800 text-red-100' : 'bg-gray-800 text-white'
          }`,
        },
        toast.message,
      )
    : null

  return { showToast, Toast }
}
