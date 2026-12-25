/** Wire shape of `GET /googlehealth/status` (never carries tokens). */
export interface GoogleHealthStatusDto {
  configured: boolean
  linked: boolean
  access_token_expires_at: string | null
  redirect_uri: string
  broken_at: string | null
  last_sync_at: string | null
  sync_overdue: boolean
}

/** Whether the server has a Google OAuth client and whether this user is linked. */
export interface GoogleHealthStatus {
  /** The server has `GOOGLE_HEALTH_CLIENT_ID` and `_SECRET` set. */
  configured: boolean
  linked: boolean
  /** The redirect URI the server sends to Google; must be registered in Google Cloud. */
  redirectUri: string
  /** When Google rejected the link; null when it works or the user removed it. */
  brokenAt: string | null
  /** The last sync that got through. */
  lastSyncAt: string | null
  /** Linked, but no sync has got through for a day. */
  syncOverdue: boolean
}
