import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export function StrategyBacktestEntries() {
  return <div className="grid gap-4 lg:grid-cols-2">
    <Card id="market-validation-form" className="scroll-mt-24">
      <CardHeader>
        <CardTitle asChild><h2>样本外与前向验证</h2></CardTitle>
        <CardDescription>在策略版本的「实证复核」预登记验证窗口，核对归档回测及前向记录。</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-wrap gap-2">
        <Button asChild size="sm" variant="outline"><Link href="/quant/strategies">打开策略版本</Link></Button>
        <Button asChild size="sm" variant="outline"><Link href="/quant/factors/research">查看因子与信号验证</Link></Button>
      </CardContent>
    </Card>
    <Card id="single-signal-replay" className="scroll-mt-24">
      <CardHeader>
        <CardTitle asChild><h2>固定回测</h2></CardTitle>
        <CardDescription>从已保存的策略信号按原交易时点和成交约束发起回放。目前支持单信号、单证券。</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-wrap gap-2">
        <Button asChild size="sm" variant="outline"><Link href="/tasks/runs?operation=strategy.run&status=SUCCEEDED">选择策略信号</Link></Button>
        <Button asChild size="sm" variant="outline"><Link href="/tasks/runs?operation=backtest.fixed">查看固定回测记录</Link></Button>
      </CardContent>
    </Card>
  </div>;
}
