// Names the picked colour under the swatches.
export function SwatchCaption({ selectedColor }: { selectedColor: string | null }) {
  if (!selectedColor) return null;
  return (
    <p className="swatch-caption">
      <strong>{selectedColor}</strong>
    </p>
  );
}
