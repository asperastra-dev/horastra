const FLEXIBLE = ['task-1', 'task-2', 'task-3', 'task-4', 'task-5']

/** Class with the colors of a task block, which each design sets in src/themes.
 * Fixed tasks have their own, others get one by the given id. */
export const getTaskColor = (id: number, isFixed: boolean): string =>
  isFixed ? 'task-fixed' : FLEXIBLE[id % FLEXIBLE.length]
