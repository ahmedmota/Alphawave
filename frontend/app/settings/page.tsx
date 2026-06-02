import SettingsClient from './SettingsClient'

export const metadata = {
  title: 'Settings — AI Quant Terminal',
  description: 'Configure email digest, webhook push, and notification preferences',
}

export default function SettingsPage() {
  return <SettingsClient />
}
