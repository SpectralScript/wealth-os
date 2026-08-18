import { FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { MarketRead } from "@/types/market";

import { ResearchSection } from "./research-workspace-frame";

type ResearchContextBarProps = {
  markets: MarketRead[];
  selectedMarketCode: string;
  symbolInput: string;
  onMarketChange: (marketCode: string) => void;
  onSymbolInputChange: (symbol: string) => void;
  onLocateSecurity: () => void;
};

export function ResearchContextBar({
  markets,
  selectedMarketCode,
  symbolInput,
  onMarketChange,
  onSymbolInputChange,
  onLocateSecurity,
}: ResearchContextBarProps) {
  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onLocateSecurity();
  }

  return (
    <ResearchSection
      description="统一设置当前市场、标的和策略，作为各研究页面共享的分析上下文。"
      title="研究上下文"
    >
      <form onSubmit={handleSubmit}>
        <FieldGroup className="grid gap-3 md:grid-cols-[0.9fr_1fr_auto] md:items-end">
        <Field>
          <FieldLabel htmlFor="research-market">市场</FieldLabel>
          <Select
            name="research_market"
            onValueChange={onMarketChange}
            value={selectedMarketCode}
          >
            <SelectTrigger aria-label="市场" id="research-market">
              <SelectValue placeholder="选择市场" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                {markets.map((market) => (
                  <SelectItem key={market.id} value={market.code}>
                    {market.code} · {market.name}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </Field>

        <Field>
          <FieldLabel htmlFor="research-symbol">标的代码</FieldLabel>
          <Input
            id="research-symbol"
            name="research_symbol"
            onChange={(event) => onSymbolInputChange(event.target.value)}
            placeholder="例如：600000.SS"
            value={symbolInput}
          />
        </Field>

        <Button disabled={!selectedMarketCode || !symbolInput.trim()} type="submit">
          定位标的
        </Button>
        </FieldGroup>
      </form>
    </ResearchSection>
  );
}
