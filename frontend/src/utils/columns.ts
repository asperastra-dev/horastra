const SHORTEST = 15 // Minutes. A shorter block is drawn about this high, or its title could not be read

/**
 * Puts blocks of a day that would cover each other side by side: short ones that follow
 * closely, or a task at the time of one that is already done.
 */
export const getColumns = (blocks: { first: number; last: number }[]): { column: number; count: number }[] => {
  const result = blocks.map(() => ({ column: 0, count: 1 }))
  const order = blocks.map((_, index) => index).sort((a, b) => blocks[a].first - blocks[b].first || a - b)

  let group: number[] = [] // Blocks joined by overlaps, they share the width equally
  let columnEnds: number[] = []
  const finishGroup = () => {
    for (const index of group) result[index].count = columnEnds.length
    group = []
    columnEnds = []
  }

  for (const index of order) {
    const { first, last } = blocks[index]
    if (columnEnds.every((end) => end <= first)) finishGroup()
    const free = columnEnds.findIndex((end) => end <= first)
    const column = free === -1 ? columnEnds.length : free
    columnEnds[column] = Math.max(last, first + SHORTEST)
    result[index].column = column
    group.push(index)
  }
  finishGroup()
  return result
}
