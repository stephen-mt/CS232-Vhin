import test from 'node:test'
import assert from 'node:assert/strict'
import { starterQuestionsFor } from '../src/workspaceModel.ts'

const columns = (...names) => ({ columns: names.map((name) => ({ name })) })
const manifest = {
  tables: {
    sales: columns('net_amount', 'region', 'order_date', 'customer_id'),
    customers: columns('customer_id', 'segment'),
    finance_plan: columns('month', 'region'),
    fulfillment: columns('carrier'),
  },
}
const prompts = (datasets, tools) =>
  starterQuestionsFor({ datasets, tools }, manifest)

test('business starters respect the selected space and available schema', () => {
  const commerce = prompts(
    ['sales', 'customers'],
    ['execute_sql', 'ontology_search'],
  )
  assert.equal(commerce.length, 3)
  assert.match(commerce[0], /revenue.*regions/i)
  assert.match(commerce[1], /customer segments/)
  assert.match(commerce[2], /policies/)
  assert.ok(!commerce.some((q) => q.includes('targets')))
})

test('a metrics-only or document-only space never suggests an SQL-only join', () => {
  assert.ok(
    !prompts(['sales', 'customers', 'finance_plan'], ['execute_metric']).some(
      (q) => /customer segments|targets/.test(q),
    ),
  )
  assert.deepEqual(prompts(['sales'], ['ontology_search']), [
    'What business definitions and policies are available?',
  ])
  assert.deepEqual(prompts(['sales'], []), [])
})

test('custom or missing schema falls back to an open data question, not demo-specific claims', () => {
  assert.deepEqual(
    starterQuestionsFor(
      { datasets: ['sales'], tools: ['execute_sql'] },
      { tables: { sales: columns('custom_field') } },
    ),
    ['Summarize the available data and show the key trends.'],
  )
  assert.deepEqual(prompts(['missing'], ['execute_sql']), [])
})
