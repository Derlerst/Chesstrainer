import { Card, Empty } from "@/components/ui";

const SECTIONS: Record<string, { title: string; stage: number; text: string }> = {
  training: { title: "Trening myślenia", stage: 2, text: "Pozycje z Twoich partii: najpierw Twoja próba, potem podpowiedź, na końcu rozwiązanie." },
  coach: { title: "Mój trener AI", stage: 2, text: "Wyjaśnienia błędów na podstawie wyników Stockfisha, bez wymyślania wariantów." },
  openings: { title: "Debiuty", stage: 3, text: "Repertuar białymi i czarnymi budowany na podstawie problemów z Twoich partii." },
  middlegame: { title: "Gra środkowa", stage: 3, text: "Plany, struktury pionkowe i ocena pozycji z uzasadnieniem." },
  endgames: { title: "Końcówki", stage: 3, text: "Stopniowany kurs od króla i pionów do realizacji przewagi." },
  stats: { title: "Statystyki", stage: 4, text: "Historia postępów, powtarzające się błędy i raporty tygodniowe." },
};

export default async function Soon({ params }: { params: Promise<{ section: string }> }) {
  const { section } = await params;
  const s = SECTIONS[section] ?? { title: "Wkrótce", stage: 2, text: "" };
  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold">{s.title}</h1>
      <Card>
        <Empty title={`Ten moduł powstanie w etapie ${s.stage}`}>
          {s.text} Najpierw zbieramy i analizujemy Twoje partie, żeby trening opierał się na rzeczywistych słabościach.
        </Empty>
      </Card>
    </div>
  );
}
