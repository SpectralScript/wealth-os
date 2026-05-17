import { FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { MarketRead } from "@/types/market";
import type { StrategyRead } from "@/types/strategy";

import { ResearchSection } from "./research-workspace-frame";

type ResearchContextBarProps = {
  markets: MarketRead[];
  strategies: StrategyRead[];
  selectedMarketCode: string;
  selectedStrategyCode: string;
  symbolInput: string;
  onMarketChange: (marketCode: string) => void;
  onStrategyChange: (strategyCode: string) => void;
  onSymbolInputChange: (symbol: string) => void;
  onLocateSecurity: () => void;
};

export function ResearchContextBar({
  markets,
  strategies,
  selectedMarketCode,
  selectedStrategyCode,
  symbolInput,
  onMarketChange,
  onStrategyChange,
  onSymbolInputChange,
  onLocateSecurity,
}: ResearchContextBarProps) {
  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onLocateSecurity();
  }

  return (
    <ResearchSection
      description="统一设置当前市场、标的和策略，作为各研究工作区共享的分析上下文。"
      title="研究上下文"
    >
      <form
        className="grid gap-3 md:grid-cols-[0.9fr_1fr_1fr_auto] md:items-end"
        onSubmit={handleSubmit}
      >
        <div className="flex flex-col gap-2">
          <Label>市场</Label>
          <Select onValueChange={onMarketChange} value={selectedMarketCode}>
            <SelectTrigger aria-label="市场">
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
        </div>

        <Label className="flex flex-col gap-2">
          标的代码
          <Input
            onChange={(event) => onSymbolInputChange(event.target.value)}
            placeholder="例如：600000.SS"
            value={symbolInput}
          />
        </Label>

        <div className="flex flex-col gap-2">
          <Label>策略</Label>
          <Select onValueChange={onStrategyChange} value={selectedStrategyCode}>
            <SelectTrigger aria-label="策略">
              <SelectValue placeholder="选择策略" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                {strategies.map((strategy) => (
                  <SelectItem key={strategy.id} value={strategy.code}>
                    {strategy.code} · {strategy.name}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>

        <Button disabled={!selectedMarketCode || !symbolInput.trim()} type="submit">
          定位标的
        </Button>
      </form>
    </ResearchSection>
  );
}
