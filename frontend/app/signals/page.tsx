import SignalsClient from './SignalsClient'

export const metadata = {
  title: 'Signal Accuracy — AI Quant Terminal',
  description: 'Directional accuracy stats for AI-generated trading signals',
}

export default function SignalsPage() {
  return <SignalsClient />
}
