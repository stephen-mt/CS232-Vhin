// Starters are affordances for browsing the real space, not intent routing.
type DataSpace = { datasets?: string[]; tools?: string[] }
type Manifest = { tables?: Record<string, { columns?: { name: string }[] }> }

export function starterQuestionsFor(
  space: DataSpace,
  manifest: Manifest,
): string[] {
  const tables = new Set(
    (space.datasets || []).filter((name) => name in (manifest.tables || {})),
  )
  const tools = new Set(space.tools || [])
  const columns = (name: string, ...fields: string[]) =>
    tables.has(name) &&
    fields.every((field) =>
      manifest.tables?.[name]?.columns?.some((c) => c.name === field),
    )
  const questions: string[] = []
  const sql = tools.has('execute_sql')
  if (tools.has('execute_metric') || sql) {
    if (columns('sales', 'net_amount', 'region'))
      questions.push(
        'How does revenue compare across regions? Show me a chart.',
      )
    if (
      sql &&
      columns('sales', 'order_date', 'net_amount') &&
      tables.has('finance_plan')
    )
      questions.push(
        'How is actual revenue performing against our monthly targets?',
      )
    if (
      sql &&
      columns('sales', 'customer_id', 'net_amount') &&
      columns('customers', 'customer_id', 'segment')
    )
      questions.push('Which customer segments bring in the most revenue?')
    if (columns('fulfillment', 'carrier'))
      questions.push('How does delivery performance vary by carrier?')
    if (tables.has('refund_events'))
      questions.push('What can we learn from the refund data?')
    if (!questions.length && tables.size)
      questions.push('Summarize the available data and show the key trends.')
  }
  if (tools.has('ontology_search'))
    questions.push('What business definitions and policies are available?')
  if (!questions.length && tools.has('ontology_get_asset_info'))
    questions.push(
      'What information is available about the data in this space?',
    )
  // Always reserve a place for a knowledge question when available.
  return questions.length > 3 && tools.has('ontology_search')
    ? [...questions.slice(0, 2), questions.at(-1)!]
    : questions.slice(0, 3)
}
