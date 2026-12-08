import { serializeJsonLd } from "@/lib/structured-data";

/** Renders one or more JSON-LD documents. Null entries are skipped. */
export function JsonLd({ data }: { data: (object | null)[] }) {
  return (
    <>
      {data
        .filter((item): item is object => item !== null)
        .map((item, index) => (
          <script key={index} type="application/ld+json" dangerouslySetInnerHTML={{ __html: serializeJsonLd(item) }} />
        ))}
    </>
  );
}
