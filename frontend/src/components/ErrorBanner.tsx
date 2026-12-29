import { describeError } from '../api/errors'
import type { ApiError } from '../types/api'
import { Icon } from './Icon'

export function ErrorBanner({ error, requestId }: { error: ApiError; requestId?: string }) {
  return (
    <div className="banner banner-danger" role="alert">
      <p className="banner-title"><Icon name="alert" size={16} /> {describeError(error)}</p>
      <p className="muted mono" style={{ fontSize: 12.5 }}>
        Code : {error.code}
        {requestId ? ` · request_id : ${requestId}` : ''}
      </p>
    </div>
  )
}
