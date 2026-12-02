"use client"

import * as React from "react"
import * as TabsPrimitive from "@radix-ui/react-tabs"

import { cn } from "@/lib/utils"

import { tabItemClasses, tabListClasses, type TabLevel } from "./tab-styles"

const Tabs = TabsPrimitive.Root
const TabPanelContext = React.createContext(false)
const TabListLevelContext = React.createContext<TabLevel>(1)

const TabsList = React.forwardRef<
  React.ElementRef<typeof TabsPrimitive.List>,
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.List> & { level?: TabLevel }
>(({ className, level, ...props }, ref) => {
  const inTabPanel = React.useContext(TabPanelContext)
  const resolvedLevel = level ?? (inTabPanel ? 2 : 1)
  return (
    <TabListLevelContext.Provider value={resolvedLevel}>
      <TabsPrimitive.List
        ref={ref}
        className={cn(tabListClasses(resolvedLevel), className)}
        data-tab-level={resolvedLevel}
        {...props}
      />
    </TabListLevelContext.Provider>
  )
})
TabsList.displayName = TabsPrimitive.List.displayName

const TabsTrigger = React.forwardRef<
  React.ElementRef<typeof TabsPrimitive.Trigger>,
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.Trigger>
>(({ className, ...props }, ref) => {
  const level = React.useContext(TabListLevelContext)
  return <TabsPrimitive.Trigger ref={ref} className={cn(tabItemClasses(level), className)} {...props} />
})
TabsTrigger.displayName = TabsPrimitive.Trigger.displayName

const TabsContent = React.forwardRef<
  React.ElementRef<typeof TabsPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.Content>
>(({ className, children, ...props }, ref) => (
  <TabsPrimitive.Content
    ref={ref}
    className={cn(
      "mt-3 min-w-0 ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2",
      className
    )}
    {...props}
  >
    <TabPanelContext.Provider value={true}>{children}</TabPanelContext.Provider>
  </TabsPrimitive.Content>
))
TabsContent.displayName = TabsPrimitive.Content.displayName

export { Tabs, TabsList, TabsTrigger, TabsContent }
