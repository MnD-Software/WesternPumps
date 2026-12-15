/** A combined HR/director account retains the existing boundaries of both duties. */
const duties: Record<string, string[]> = { hr_director: ["hr_officer", "hr_manager", "managing_director"] };
export const roleMatches = (role: string | null | undefined, allowed: readonly string[]) =>
  Boolean(role && (allowed.includes(role) || duties[role]?.some((duty) => allowed.includes(duty))));
