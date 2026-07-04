import { createFileRoute } from "@tanstack/react-router"
import {
  flexRender,
  getCoreRowModel,
  useReactTable,
} from "@tanstack/react-table"
import { useEffect, useMemo, useState } from "react"

import { AppShell } from "@/components/layout/AppShell"
import { EmptyState } from "@/components/patterns/empty-state"
import { MultiSelectFilter } from "@/components/patterns/multi-select-filter"
import { PaginatedListPanel } from "@/components/patterns/paginated-list-panel"
import { reviewListColumns } from "@/components/reviews/review-table-columns"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { useReviewsPage } from "@/hooks/use-reviews"
import { useOrgRepositoriesOptions } from "@/hooks/use-teams"
import { parsePageSearch } from "@/lib/pagination"

const STATUS_OPTIONS = [
  { value: "pending", label: "Pending" },
  { value: "running", label: "Running" },
  { value: "completed", label: "Completed" },
  { value: "failed", label: "Failed" },
] as const

const REVIEW_TYPE_OPTIONS = [
  { value: "full_review", label: "Full review" },
  { value: "followup", label: "Follow-up" },
] as const

type ReviewsSearch = {
  page: number
  q: string
  status: string
  review_type: string
  repo: string[]
}

function parseReviewsSearch(search: Record<string, unknown>): ReviewsSearch {
  const base = parsePageSearch(search)
  const status = typeof search.status === "string" ? search.status : "all"
  const review_type =
    typeof search.review_type === "string" ? search.review_type : "all"
  const repoRaw = search.repo
  const repo =
    typeof repoRaw === "string"
      ? repoRaw.split(",").filter(Boolean)
      : Array.isArray(repoRaw)
        ? repoRaw.filter((value): value is string => typeof value === "string")
        : []
  return { ...base, status, review_type, repo }
}

export const Route = createFileRoute("/reviews/")({
  validateSearch: parseReviewsSearch,
  component: ReviewsPage,
})

function ReviewSearchInput({
  q,
  onQueryChange,
}: {
  q: string
  onQueryChange: (value: string) => void
}) {
  const [searchInput, setSearchInput] = useState(q)

  useEffect(() => {
    const trimmed = searchInput.trim()
    if (trimmed === q) {
      return
    }
    const timeout = window.setTimeout(() => {
      onQueryChange(trimmed)
    }, 300)
    return () => window.clearTimeout(timeout)
  }, [searchInput, q, onQueryChange])

  return (
    <Input
      value={searchInput}
      onChange={(event) => setSearchInput(event.target.value)}
      placeholder="Search PR #, title, repository, author…"
      className="max-w-md"
    />
  )
}

function ReviewsPage() {
  const navigate = Route.useNavigate()
  const { page, q, status, review_type, repo } = Route.useSearch()
  const orgRepos = useOrgRepositoriesOptions()
  const reviews = useReviewsPage({ page, q, status, review_type, repo })

  const repoOptions = useMemo(() => {
    const names = new Set<string>()
    for (const row of orgRepos.data?.items ?? []) {
      if (row.repo_full_name) {
        names.add(row.repo_full_name)
      }
    }
    return [...names].toSorted()
  }, [orgRepos.data?.items])

  const total = reviews.data?.total ?? 0
  const hasFilters =
    q.trim() !== "" ||
    status !== "all" ||
    review_type !== "all" ||
    repo.length > 0

  const description = hasFilters
    ? `${total} review${total === 1 ? "" : "s"} matching filters`
    : `${total} review${total === 1 ? "" : "s"}`

  const columns = useMemo(() => reviewListColumns({ includeRepo: true }), [])

  const table = useReactTable({
    data: reviews.data?.items ?? [],
    columns,
    getCoreRowModel: getCoreRowModel(),
  })

  function goToPage(nextPage: number) {
    void navigate({ search: { page: nextPage, q, status, review_type, repo } })
  }

  function updateFilters(
    patch: Partial<Pick<ReviewsSearch, "status" | "review_type" | "repo">>,
  ) {
    void navigate({
      search: {
        page: 1,
        q,
        status: patch.status ?? status,
        review_type: patch.review_type ?? review_type,
        repo: patch.repo ?? repo,
      },
    })
  }

  return (
    <AppShell title="Reviews" description={description}>
      <div className="mb-4 flex flex-col gap-3">
        <ReviewSearchInput
          key={q}
          q={q}
          onQueryChange={(trimmed) => {
            void navigate({
              search: { page: 1, q: trimmed, status, review_type, repo },
              replace: true,
            })
          }}
        />
        <div className="flex flex-wrap gap-2">
          <Select
            value={status}
            onValueChange={(value) => updateFilters({ status: value })}
          >
            <SelectTrigger className="w-36">
              <SelectValue placeholder="Status" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="all">All status</SelectItem>
                {STATUS_OPTIONS.map((option) => (
                  <SelectItem key={option.value} value={option.value}>
                    {option.label}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>

          <Select
            value={review_type}
            onValueChange={(value) => updateFilters({ review_type: value })}
          >
            <SelectTrigger className="w-40">
              <SelectValue placeholder="Type" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="all">All types</SelectItem>
                {REVIEW_TYPE_OPTIONS.map((option) => (
                  <SelectItem key={option.value} value={option.value}>
                    {option.label}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>

          <MultiSelectFilter
            options={repoOptions.map((name) => ({ value: name, label: name }))}
            selected={repo}
            onSelectedChange={(next) => updateFilters({ repo: next })}
            emptyLabel="All repositories"
            searchPlaceholder="Search repositories…"
            className="w-56"
          />
        </div>
      </div>

      <PaginatedListPanel
        query={reviews}
        page={page}
        onPageChange={goToPage}
      >
        {(reviewList) => (
          <Table>
            <TableHeader>
              {table.getHeaderGroups().map((headerGroup) => (
                <TableRow key={headerGroup.id}>
                  {headerGroup.headers.map((header) => (
                    <TableHead key={header.id}>
                      {header.isPlaceholder
                        ? null
                        : flexRender(
                            header.column.columnDef.header,
                            header.getContext(),
                          )}
                    </TableHead>
                  ))}
                </TableRow>
              ))}
            </TableHeader>
            <TableBody>
              {reviewList.length ? (
                table.getRowModel().rows.map((row) => (
                  <TableRow key={row.id}>
                    {row.getVisibleCells().map((cell) => (
                      <TableCell key={cell.id}>
                        {flexRender(
                          cell.column.columnDef.cell,
                          cell.getContext(),
                        )}
                      </TableCell>
                    ))}
                  </TableRow>
                ))
              ) : (
                <EmptyState colSpan={columns.length}>
                  {hasFilters ? (
                    "No reviews match your search or filters."
                  ) : (
                    <>
                      No reviews yet
                    </>
                  )}
                </EmptyState>
              )}
            </TableBody>
          </Table>
        )}
      </PaginatedListPanel>
    </AppShell>
  )
}
