import * as React from "react"
import { XIcon } from "lucide-react"
import { Dialog as DialogPrimitive } from "radix-ui"

import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"

const NESTED_OVERLAY_OPEN_SELECTOR = [
  '[data-slot="select-content"][data-state="open"]',
  '[data-slot="dropdown-menu-content"][data-state="open"]',
  '[data-slot="dropdown-menu-sub-content"][data-state="open"]',
].join(", ")

const NESTED_OVERLAY_CONTENT_SELECTOR = [
  '[data-slot="select-content"]',
  '[data-slot="dropdown-menu-content"]',
  '[data-slot="dropdown-menu-sub-content"]',
  '[role="listbox"]',
  "[data-radix-select-content]",
].join(", ")

const NESTED_OVERLAY_FLAG_RESET_MS = 300

let nestedOverlayWasOpenOnPointerDown = false
let resetNestedOverlayFlagTimer: ReturnType<typeof setTimeout> | undefined

function isNestedOverlayOpen() {
  return document.querySelector(NESTED_OVERLAY_OPEN_SELECTOR) !== null
}

function scheduleResetNestedOverlayFlag() {
  if (resetNestedOverlayFlagTimer !== undefined) {
    clearTimeout(resetNestedOverlayFlagTimer)
  }

  resetNestedOverlayFlagTimer = setTimeout(() => {
    nestedOverlayWasOpenOnPointerDown = false
    resetNestedOverlayFlagTimer = undefined
  }, NESTED_OVERLAY_FLAG_RESET_MS)
}

if (typeof document !== "undefined") {
  document.addEventListener(
    "pointerdown",
    () => {
      nestedOverlayWasOpenOnPointerDown = isNestedOverlayOpen()
    },
    true,
  )

  document.addEventListener(
    "pointerup",
    () => {
      if (nestedOverlayWasOpenOnPointerDown) {
        scheduleResetNestedOverlayFlag()
      }
    },
    true,
  )
}

function getDismissEventTarget(event: Event) {
  if (
    "detail" in event &&
    event.detail != null &&
    typeof event.detail === "object" &&
    "originalEvent" in event.detail &&
    event.detail.originalEvent instanceof Event
  ) {
    return event.detail.originalEvent.target
  }

  return event.target
}

function shouldPreventDialogDismiss(event: Event) {
  if (nestedOverlayWasOpenOnPointerDown || isNestedOverlayOpen()) {
    return true
  }

  const target = getDismissEventTarget(event)

  if (target instanceof Element) {
    return Boolean(target.closest(NESTED_OVERLAY_CONTENT_SELECTOR))
  }

  return false
}

function preventDialogDismissWhenNestedOverlayOpen(event: Event) {
  if (shouldPreventDialogDismiss(event)) {
    event.preventDefault()
  }
}

function Dialog({
  onOpenChange,
  ...props
}: React.ComponentProps<typeof DialogPrimitive.Root>) {
  return (
    <DialogPrimitive.Root
      data-slot="dialog"
      onOpenChange={(open) => {
        if (!open && nestedOverlayWasOpenOnPointerDown) {
          return
        }
        onOpenChange?.(open)
      }}
      {...props}
    />
  )
}

function DialogTrigger({
  ...props
}: React.ComponentProps<typeof DialogPrimitive.Trigger>) {
  return <DialogPrimitive.Trigger data-slot="dialog-trigger" {...props} />
}

function DialogPortal({
  ...props
}: React.ComponentProps<typeof DialogPrimitive.Portal>) {
  return <DialogPrimitive.Portal data-slot="dialog-portal" {...props} />
}

function DialogClose({
  ...props
}: React.ComponentProps<typeof DialogPrimitive.Close>) {
  return <DialogPrimitive.Close data-slot="dialog-close" {...props} />
}

function DialogOverlay({
  className,
  onPointerDown,
  ...props
}: React.ComponentProps<typeof DialogPrimitive.Overlay>) {
  return (
    <DialogPrimitive.Overlay
      data-slot="dialog-overlay"
      className={cn(
        "fixed inset-0 z-50 bg-black/50 data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:animate-in data-[state=open]:fade-in-0",
        className
      )}
      onPointerDown={(event) => {
        if (nestedOverlayWasOpenOnPointerDown) {
          event.preventDefault()
        }
        onPointerDown?.(event)
      }}
      {...props}
    />
  )
}

function DialogContent({
  className,
  children,
  showCloseButton = true,
  onPointerDownOutside,
  onInteractOutside,
  onFocusOutside,
  onEscapeKeyDown,
  ...props
}: React.ComponentProps<typeof DialogPrimitive.Content> & {
  showCloseButton?: boolean
}) {
  return (
    <DialogPortal data-slot="dialog-portal">
      <DialogOverlay />
      <DialogPrimitive.Content
        data-slot="dialog-content"
        className={cn(
          "fixed top-[50%] left-[50%] z-50 grid w-full max-w-[calc(100%-2rem)] translate-x-[-50%] translate-y-[-50%] gap-4 rounded-lg border bg-background p-6 shadow-lg duration-200 outline-none data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=open]:zoom-in-95 sm:max-w-lg",
          className
        )}
        onPointerDownOutside={(event) => {
          preventDialogDismissWhenNestedOverlayOpen(event)
          onPointerDownOutside?.(event)
        }}
        onInteractOutside={(event) => {
          preventDialogDismissWhenNestedOverlayOpen(event)
          onInteractOutside?.(event)
        }}
        onFocusOutside={(event) => {
          preventDialogDismissWhenNestedOverlayOpen(event)
          onFocusOutside?.(event)
        }}
        onEscapeKeyDown={(event) => {
          if (isNestedOverlayOpen()) {
            event.preventDefault()
          }
          onEscapeKeyDown?.(event)
        }}
        {...props}
      >
        {children}
        {showCloseButton && (
          <DialogPrimitive.Close
            data-slot="dialog-close"
            className="absolute top-4 right-4 rounded-xs opacity-70 ring-offset-background transition-opacity hover:opacity-100 focus:ring-2 focus:ring-ring focus:ring-offset-2 focus:outline-hidden disabled:pointer-events-none data-[state=open]:bg-accent data-[state=open]:text-muted-foreground [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4"
          >
            <XIcon />
            <span className="sr-only">Close</span>
          </DialogPrimitive.Close>
        )}
      </DialogPrimitive.Content>
    </DialogPortal>
  )
}

function DialogHeader({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="dialog-header"
      className={cn("flex flex-col gap-2 text-center sm:text-left", className)}
      {...props}
    />
  )
}

function DialogFooter({
  className,
  showCloseButton = false,
  children,
  ...props
}: React.ComponentProps<"div"> & {
  showCloseButton?: boolean
}) {
  return (
    <div
      data-slot="dialog-footer"
      className={cn(
        "flex flex-col-reverse gap-2 sm:flex-row sm:justify-end",
        className
      )}
      {...props}
    >
      {children}
      {showCloseButton && (
        <DialogPrimitive.Close asChild>
          <Button variant="outline">Close</Button>
        </DialogPrimitive.Close>
      )}
    </div>
  )
}

function DialogTitle({
  className,
  ...props
}: React.ComponentProps<typeof DialogPrimitive.Title>) {
  return (
    <DialogPrimitive.Title
      data-slot="dialog-title"
      className={cn("text-lg leading-none font-semibold", className)}
      {...props}
    />
  )
}

function DialogDescription({
  className,
  ...props
}: React.ComponentProps<typeof DialogPrimitive.Description>) {
  return (
    <DialogPrimitive.Description
      data-slot="dialog-description"
      className={cn("text-sm text-muted-foreground", className)}
      {...props}
    />
  )
}

export {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogOverlay,
  DialogPortal,
  DialogTitle,
  DialogTrigger,
}
