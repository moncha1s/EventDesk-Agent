import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import { StatusBadge } from '@/components/common/StatusBadge'
import { initials } from '@/lib/format'
import type { Profile } from '@/lib/types'

export function ProfileHeader({ profile }: { profile: Profile }) {
  return (
    <div className="mb-6 flex items-center gap-3">
      <Avatar className="size-11">
        <AvatarFallback>{initials(profile.full_name)}</AvatarFallback>
      </Avatar>
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <h1 className="truncate text-xl font-semibold tracking-tight">{profile.full_name}</h1>
          <StatusBadge status={profile.role} tone={profile.role === 'officer' ? 'brand' : 'neutral'} />
        </div>
        <p className="truncate text-sm text-muted-foreground">{profile.email}</p>
      </div>
    </div>
  )
}
