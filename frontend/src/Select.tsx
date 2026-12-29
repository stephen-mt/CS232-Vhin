import { Children, isValidElement, useState, type ReactNode } from 'react'
import * as Primitive from '@radix-ui/react-select'
import * as Popover from '@radix-ui/react-popover'
import { Command } from 'cmdk'
import { Check, ChevronDown, ChevronUp, Search, X } from 'lucide-react'

export type SelectOption = {
  value: string
  label: string
  description?: string
  icon?: ReactNode
  disabled?: boolean
}

type Props = {
  id?: string
  'aria-label'?: string
  'aria-labelledby'?: string
  disabled?: boolean
  value: string
  onChange: (event: { target: { value: string } }) => void
  children?: ReactNode
  options?: SelectOption[]
  placeholder?: string
  menuLabel?: string
  className?: string
  rich?: boolean
  searchable?: boolean
  searchPlaceholder?: string
}

// Accept simple <option> children for filters; richer pickers use metadata.
// The actual UI uses Radix's accessible, keyboard-driven listbox throughout.
function readOptions(children: ReactNode): SelectOption[] {
  return Children.toArray(children).flatMap((child) => {
    if (
      !isValidElement<{
        value?: string
        disabled?: boolean
        children?: ReactNode
      }>(child)
    )
      return []
    if (child.type !== 'option') return readOptions(child.props.children)
    const label = Children.toArray(child.props.children).join('')
    return [
      {
        value: String(child.props.value ?? label),
        label,
        disabled: child.props.disabled,
      },
    ]
  })
}

function searchFilter(value: string, query: string, keywords: string[] = []) {
  const clean = (s: string) =>
    s
      .normalize('NFD')
      .replace(/\p{Diacritic}/gu, '')
      .replace(/đ/gi, 'd')
      .toLowerCase()
  const terms = clean(query).trim().split(/\s+/).filter(Boolean)
  const label = clean(keywords[0] || '')
  const searchableText = clean([value, ...keywords].join(' '))
  if (!terms.every((term) => searchableText.includes(term))) return 0
  return terms.every((term) => label.includes(term)) ? 1 : 0.5
}

export function Select({
  id,
  value,
  onChange,
  children,
  options,
  disabled,
  placeholder = 'Select an option',
  menuLabel,
  className = '',
  rich = false,
  searchable = false,
  searchPlaceholder,
  'aria-label': ariaLabel,
  'aria-labelledby': labelledBy,
}: Props) {
  const items = options ?? readOptions(children)
  const selected = items.find((item) => item.value === value)
  if (searchable || items.length > 12)
    return (
      <SearchableSelect
        items={items}
        selected={selected}
        id={id}
        disabled={disabled}
        placeholder={placeholder}
        menuLabel={menuLabel}
        searchPlaceholder={
          searchPlaceholder ||
          (ariaLabel
            ? 'Search ' +
              ariaLabel.toLowerCase().replace(/^select |^filter /, '') +
              ' options'
            : 'Search options')
        }
        className={className}
        rich={rich}
        ariaLabel={ariaLabel}
        labelledBy={labelledBy}
        choose={(v) => onChange({ target: { value: v } })}
      />
    )
  // Radix reserves the empty string for its placeholder. Empty values in Vhin
  // are legitimate choices (e.g. "Total" and "Root domain").
  const encode = (v: string) => 'v:' + v
  return (
    <Primitive.Root
      value={selected ? encode(selected.value) : ''}
      disabled={disabled || items.length === 0}
      onValueChange={(v) => onChange({ target: { value: v.slice(2) } })}
    >
      <Primitive.Trigger
        id={id}
        aria-label={ariaLabel}
        aria-labelledby={labelledBy}
        className={'picker-trigger ' + (rich ? 'picker-rich ' : '') + className}
        data-value={selected?.value}
        title={selected?.label}
      >
        {selected?.icon && (
          <span aria-hidden className="picker-icon">
            {selected.icon}
          </span>
        )}
        <span className="picker-value">
          <Primitive.Value
            placeholder={items.length ? placeholder : 'No options'}
          />
          {rich && selected?.description && (
            <span className="picker-subtitle">{selected.description}</span>
          )}
        </span>
        <Primitive.Icon asChild>
          <ChevronDown className="picker-chevron" size={16} />
        </Primitive.Icon>
      </Primitive.Trigger>
      <Primitive.Portal>
        <Primitive.Content
          position="popper"
          sideOffset={6}
          collisionPadding={12}
          align="start"
          className={'picker-menu ' + (rich ? 'picker-menu-rich' : '')}
          data-vhin-select-menu=""
        >
          {menuLabel && <div className="picker-menu-heading">{menuLabel}</div>}
          <Primitive.ScrollUpButton className="picker-scroll">
            <ChevronUp size={16} />
          </Primitive.ScrollUpButton>
          <Primitive.Viewport className="picker-options">
            {items.map((item) => (
              <Primitive.Item
                key={item.value}
                value={encode(item.value)}
                textValue={item.label}
                disabled={item.disabled}
                data-value={item.value}
                className="picker-option"
              >
                {item.icon && (
                  <span className="picker-icon" aria-hidden>
                    {item.icon}
                  </span>
                )}
                <span className="picker-option-copy">
                  <Primitive.ItemText>{item.label}</Primitive.ItemText>
                  {item.description && <small>{item.description}</small>}
                </span>
                <Primitive.ItemIndicator className="picker-check">
                  <Check size={16} />
                </Primitive.ItemIndicator>
              </Primitive.Item>
            ))}
          </Primitive.Viewport>
          <Primitive.ScrollDownButton className="picker-scroll">
            <ChevronDown size={16} />
          </Primitive.ScrollDownButton>
        </Primitive.Content>
      </Primitive.Portal>
    </Primitive.Root>
  )
}

// For long lists (ontology concepts, stored results), a real filterable
// listbox is more useful than scrolling. cmdk handles keyboard navigation
// and filtering; Radix manages positioning, dismissal and focus restoration.
function SearchableSelect({
  items,
  selected,
  id,
  disabled,
  placeholder,
  menuLabel,
  searchPlaceholder,
  className,
  rich,
  ariaLabel,
  labelledBy,
  choose,
}: {
  items: SelectOption[]
  selected?: SelectOption
  id?: string
  disabled?: boolean
  placeholder: string
  menuLabel?: string
  searchPlaceholder: string
  className: string
  rich: boolean
  ariaLabel?: string
  labelledBy?: string
  choose: (value: string) => void
}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  return (
    <Popover.Root
      open={open}
      onOpenChange={(next) => {
        setOpen(next)
        if (!next) setQuery('')
      }}
      modal
    >
      <Popover.Trigger asChild>
        <button
          type="button"
          role="combobox"
          id={id}
          aria-label={ariaLabel}
          aria-labelledby={labelledBy}
          disabled={disabled || items.length === 0}
          className={
            'picker-trigger ' + (rich ? 'picker-rich ' : '') + className
          }
          data-value={selected?.value}
          data-placeholder={!selected ? '' : undefined}
          title={selected?.label}
        >
          {selected?.icon && (
            <span aria-hidden className="picker-icon">
              {selected.icon}
            </span>
          )}
          <span className="picker-value">
            <span>
              {selected?.label ?? (items.length ? placeholder : 'No options')}
            </span>
            {rich && selected?.description && (
              <span className="picker-subtitle">{selected.description}</span>
            )}
          </span>
          <ChevronDown className="picker-chevron" size={16} />
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          sideOffset={6}
          collisionPadding={12}
          align="start"
          aria-label={menuLabel ?? ariaLabel ?? 'Choose an option'}
          className="picker-menu picker-search-menu"
          data-vhin-select-menu=""
        >
          {menuLabel && <div className="picker-menu-heading">{menuLabel}</div>}
          <Command
            label={menuLabel ?? ariaLabel ?? 'Find options'}
            filter={searchFilter}
            loop
            defaultValue={selected ? 'v:' + selected.value : undefined}
          >
            <div className="picker-search">
              <Search size={16} />
              <Command.Input
                aria-label={searchPlaceholder}
                placeholder={searchPlaceholder + '…'}
                value={query}
                onValueChange={setQuery}
              />
              {query && (
                <button
                  type="button"
                  className="iconbtn"
                  aria-label="Clear option search"
                  onClick={() => setQuery('')}
                >
                  <X size={14} />
                </button>
              )}
            </div>
            <Command.List className="picker-options">
              <Command.Empty className="picker-empty">
                No matches. Try a different search.
              </Command.Empty>
              {items.map((item) => (
                <Command.Item
                  key={item.value}
                  value={'v:' + item.value}
                  keywords={[item.label, item.description ?? '']}
                  disabled={item.disabled}
                  className="picker-option"
                  data-value={item.value}
                  data-current={item.value === selected?.value ? '' : undefined}
                  onSelect={() => {
                    choose(item.value)
                    setOpen(false)
                    setQuery('')
                  }}
                >
                  {item.icon && (
                    <span className="picker-icon" aria-hidden>
                      {item.icon}
                    </span>
                  )}
                  <span className="picker-option-copy">
                    <span>{item.label}</span>
                    {item.description && <small>{item.description}</small>}
                  </span>
                  {item.value === selected?.value && (
                    <span className="picker-check">
                      <Check size={16} />
                    </span>
                  )}
                </Command.Item>
              ))}
            </Command.List>
          </Command>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}
