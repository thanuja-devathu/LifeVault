import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { queryKeys } from '../../hooks/queries'
import { AppLayout } from './AppLayout'

function Location() {
  return <div data-testid="location">{useLocation().pathname}</div>
}

describe('AppLayout storage meter', () => {
  it('opens storage settings from the sidebar meter', async () => {
    const client = new QueryClient()
    client.setQueryData(queryKeys.dashboard, {
      storage_used_bytes: 1024,
      storage_budget_bytes: 2048,
    })
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/']}>
          <Routes>
            <Route element={<AppLayout />}>
              <Route path="*" element={<Location />} />
            </Route>
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    expect(screen.getByRole('progressbar', { name: 'Storage used' })).toHaveAttribute(
      'aria-valuenow',
      '50',
    )
    await userEvent.click(screen.getByRole('link', { name: 'Open storage settings' }))
    expect(screen.getByTestId('location')).toHaveTextContent('/settings/storage')
  })
})
