import { useEffect } from 'react'

const APP_NAME = 'EMI Due Reminder Agent'

export function usePageTitle(page?: string) {
  useEffect(() => {
    document.title = page ? `${page} | ${APP_NAME}` : APP_NAME
  }, [page])
}
