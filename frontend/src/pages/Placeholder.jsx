export default function Placeholder({ title, sprint }) {
  return (
    <div>
      <h1 className="text-2xl font-bold">{title}</h1>
      <div className="card mt-4 text-sm text-slate">This screen is planned for {sprint}.</div>
    </div>
  )
}
