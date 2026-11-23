/** sha256(json.dumps({"kind","channel_id","body"}, sort_keys=True)) as hex, like approvals/hashing.py. */
export async function payloadSha256(kind: string, channelId: string, body: string) {
  const json = `{"body": ${JSON.stringify(body)}, "channel_id": ${JSON.stringify(channelId)}, "kind": ${JSON.stringify(kind)}}`
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(json))
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('')
}
