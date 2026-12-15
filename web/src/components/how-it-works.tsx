import { BellRing, Bot, Search } from 'lucide-react'

import { Reveal, RevealItem } from '@/components/motion/reveal'
import { AnimatedLink } from '@/components/skiper/animated-link'
import { SectionTitle } from '@/components/watchlist'

const STEPS = [
  {
    time: 'Every 3h',
    icon: Search,
    title: 'The script checks every source',
    body: 'Product pages, PriceSpy, PriceRunner and HotUKDeals, shop by shop. Only new, in-stock, matching listings from shops you haven’t blocked count.',
  },
  {
    time: 'If it matters',
    icon: BellRing,
    title: 'An alert in Discord',
    body: 'When an item hits your target, drops £10 or 5%, or gets a new HotUKDeals post. Nothing changed means no message.',
  },
  {
    time: 'Any time',
    icon: Bot,
    title: 'Run it from Discord',
    body: 'Slash commands in your price channel add and remove items, change targets, pause alerts and show today’s prices.',
  },
]

const COMMANDS = [
  ['/add', 'track a link'],
  ['/remove', 'stop tracking'],
  ['/target', 'change a target'],
  ['/prices', 'best prices now'],
  ['/check', 'check everything now'],
  ['/stop', 'pause alerts'],
  ['/start', 'resume alerts'],
  ['/status', 'alerts on? last check?'],
]

const SOURCES = [
  { name: 'PriceSpy UK', href: 'https://pricespy.co.uk' },
  { name: 'PriceRunner UK', href: 'https://www.pricerunner.com' },
  { name: 'HotUKDeals', href: 'https://www.hotukdeals.com' },
]

export function HowItWorks() {
  return (
    <section id="how" className="py-16 sm:py-24">
      <div className="container-page">
        <SectionTitle eyebrow="How it works" title="Quiet until it matters" />
        <Reveal className="grid gap-5 md:grid-cols-3">
          {STEPS.map(({ time, icon: Icon, title, body }) => (
            <RevealItem key={time} className="glass rounded-2xl p-6">
              <div className="flex items-center justify-between">
                <span className="grid size-10 place-items-center rounded-xl bg-white/5 text-cool">
                  <Icon className="size-5" aria-hidden="true" />
                </span>
                <span className="price text-sm text-muted-foreground">{time}</span>
              </div>
              <h3 className="mt-5 font-semibold">{title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{body}</p>
            </RevealItem>
          ))}
        </Reveal>
        <ul className="mt-8 flex flex-wrap gap-2" aria-label="Discord commands">
          {COMMANDS.map(([cmd, what]) => (
            <li key={cmd} className="rounded-full border border-white/8 bg-white/[0.03] px-3 py-1.5 text-sm">
              <code className="font-mono text-deal">{cmd}</code>
              <span className="ml-2 text-muted-foreground">{what}</span>
            </li>
          ))}
        </ul>
        <p className="mt-10 text-sm text-muted-foreground">
          Prices from{' '}
          {SOURCES.map((s, i) => (
            <span key={s.name}>
              <AnimatedLink href={s.href} external className="text-foreground">
                {s.name}
              </AnimatedLink>
              {i < SOURCES.length - 2 ? ', ' : i === SOURCES.length - 2 ? ' and ' : ''}
            </span>
          ))}
          , plus retailer pages. Always check the price in your basket before buying.
        </p>
      </div>
    </section>
  )
}
