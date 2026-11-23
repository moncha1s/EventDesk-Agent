import { createClient } from '@supabase/supabase-js'

const url = import.meta.env.VITE_SUPABASE_URL ?? 'http://127.0.0.1:54321'
const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY ?? ''

if (!key) console.warn('VITE_SUPABASE_PUBLISHABLE_KEY is not set (web/.env.local)')

/** Browser client: publishable key only. Never put the secret key in web/. */
export const supabase = createClient(url, key)
