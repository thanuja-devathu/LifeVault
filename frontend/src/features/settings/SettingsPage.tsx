import { Link, useParams } from 'react-router-dom'
import { PageHeader } from '../../components/feedback/feedback'
import { AboutSection } from './AboutSection'
import { GeneralSection } from './GeneralSection'
import { IndexingSection } from './IndexingSection'
import { StorageSection } from './StorageSection'
import s from './settings.module.css'

const SECTIONS = [
  { id: 'general', label: 'General' },
  { id: 'indexing', label: 'Indexing' },
  { id: 'storage', label: 'Storage' },
  { id: 'about', label: 'About' },
] as const

type SectionId = (typeof SECTIONS)[number]['id']

function resolveSection(value: string | undefined): SectionId {
  return SECTIONS.find((section) => section.id === value)?.id ?? 'general'
}

export function SettingsPage() {
  const { section } = useParams()
  const active = resolveSection(section)

  return (
    <div>
      <PageHeader title="Settings" />
      <div className={s.layout}>
        <nav className={s.nav} aria-label="Settings sections">
          {SECTIONS.map((sectionItem) => (
            <Link
              key={sectionItem.id}
              to={`/settings/${sectionItem.id}`}
              aria-current={sectionItem.id === active ? 'page' : undefined}
              className={`${s.navLink} ${sectionItem.id === active ? s.navLinkActive : ''}`}
            >
              {sectionItem.label}
            </Link>
          ))}
        </nav>
        <div>
          {active === 'general' && <GeneralSection />}
          {active === 'indexing' && <IndexingSection />}
          {active === 'storage' && <StorageSection />}
          {active === 'about' && <AboutSection />}
        </div>
      </div>
    </div>
  )
}
