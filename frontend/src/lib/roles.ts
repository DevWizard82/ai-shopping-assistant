export type UserRole = 'user' | 'curator' | 'admin';

export function canManageCatalogue(
  role: UserRole | string | null | undefined,
): boolean {
  return role === 'curator' || role === 'admin';
}
