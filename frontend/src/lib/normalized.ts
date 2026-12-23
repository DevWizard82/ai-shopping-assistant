import type {
  AttributeScalarRead,
  ValueState,
  VersionScalarRead,
} from '../api/types';

export type BadgeTone = 'neutral' | 'success' | 'danger' | 'warning' | 'accent';

const STATE_TONES: Record<ValueState, BadgeTone> = {
  explicit: 'success',
  extracted: 'accent',
  manual: 'success',
  missing: 'neutral',
  unknown: 'neutral',
  ambiguous: 'warning',
  conflicting: 'danger',
};

export function attributeStateTone(state: ValueState): BadgeTone {
  return STATE_TONES[state] ?? 'neutral';
}

function formatVersion(version: VersionScalarRead): string {
  const parts = [version.major, version.minor, version.patch].filter(
    (part): part is number => part !== null && part !== undefined,
  );
  return parts.join('.');
}

export function formatAttributeScalar(value: AttributeScalarRead): string {
  switch (value.kind) {
    case 'text':
      return value.display || value.original;
    case 'quantity':
    case 'attribute_measure':
      return `${value.amount} ${value.unit}`.trim();
    case 'boolean':
      return value.value ? 'Yes' : 'No';
    case 'categorical':
      return value.canonical || value.original;
    case 'display_resolution':
      return `${value.short_side_px}×${value.long_side_px} px`;
    case 'gtin':
      return value.value;
    case 'mpn':
      return value.manufacturer_scope
        ? `${value.value} (${value.manufacturer_scope})`
        : value.value;
    case 'version':
      return formatVersion(value);
    case 'operating_system':
      return value.version
        ? `${value.family} ${formatVersion(value.version)}`
        : value.family;
    default:
      return 'Unsupported value';
  }
}
