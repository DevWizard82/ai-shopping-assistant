import type {
  MatchOutcome,
  OverallRelation,
  SignalDirection,
} from '../api/types';

export type MatchingBadgeTone =
  | 'neutral'
  | 'success'
  | 'danger'
  | 'warning'
  | 'accent';

const RELATION_LABELS: Record<OverallRelation, string> = {
  same_product: 'Same product',
  same_family_different_variant: 'Same family · different variant',
  different_family: 'Different family',
  uncertain: 'Uncertain · review',
  conflict: 'Conflict · review',
};

const RELATION_TONES: Record<OverallRelation, MatchingBadgeTone> = {
  same_product: 'success',
  same_family_different_variant: 'warning',
  different_family: 'danger',
  uncertain: 'warning',
  conflict: 'danger',
};

const OUTCOME_LABELS: Record<MatchOutcome, string> = {
  match: 'Match',
  possible_match: 'Possible match',
  no_match: 'No match',
  insufficient_information: 'Insufficient information',
  conflict: 'Conflict',
};

const OUTCOME_TONES: Record<MatchOutcome, MatchingBadgeTone> = {
  match: 'success',
  possible_match: 'warning',
  no_match: 'neutral',
  insufficient_information: 'warning',
  conflict: 'danger',
};

const DIRECTION_LABELS: Record<SignalDirection, string> = {
  supports: 'Supports',
  opposes: 'Opposes',
  neutral: 'Neutral',
};

const DIRECTION_TONES: Record<SignalDirection, MatchingBadgeTone> = {
  supports: 'success',
  opposes: 'danger',
  neutral: 'neutral',
};

export function relationLabel(relation: OverallRelation): string {
  return RELATION_LABELS[relation] ?? relation;
}

export function relationTone(relation: OverallRelation): MatchingBadgeTone {
  return RELATION_TONES[relation] ?? 'neutral';
}

export function outcomeLabel(outcome: MatchOutcome): string {
  return OUTCOME_LABELS[outcome] ?? outcome;
}

export function outcomeTone(outcome: MatchOutcome): MatchingBadgeTone {
  return OUTCOME_TONES[outcome] ?? 'neutral';
}

export function directionLabel(direction: SignalDirection): string {
  return DIRECTION_LABELS[direction] ?? direction;
}

export function directionTone(direction: SignalDirection): MatchingBadgeTone {
  return DIRECTION_TONES[direction] ?? 'neutral';
}
