import { ExactMathPanel } from '@/ui/components/ExactMathPanel';

export function CalculatorsPage() {
  return (
    <div className="flex h-full flex-col">
      <div className="h-herr"><h1 className="font-semibold">Calculadoras</h1></div>
      <div className="h-rueda px-3 py-4"><div className="max-w-3xl"><ExactMathPanel /></div></div>
    </div>
  );
}
