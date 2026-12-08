import { Link } from 'react-router-dom'
import { PageHeader } from '../components/PageHeader'

export function NotFoundPage() {
  return (
    <div className="card not-found-card">
      <PageHeader title="Page not found" description="That CIMS view does not exist." />
      <Link className="button button--primary" to="/compounds">
        Return to compounds
      </Link>
    </div>
  )
}
