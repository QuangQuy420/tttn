interface PageSizeSelectProps {
  value: number;
  options: readonly number[];
  onChange: (pageSize: number) => void;
}

// "Hiển thị [8] sản phẩm" — items-per-page picker shown next to <Pagination>. Unlike Pagination it
// also renders when there is only one page, so the size can still be changed.
export function PageSizeSelect({ value, options, onChange }: PageSizeSelectProps) {
  return (
    <label className="page-size-select">
      Hiển thị
      <select
        aria-label="Số sản phẩm mỗi trang"
        className="page-size-select__input"
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
      >
        {options.map((option) => (
          <option key={option} value={option}>
            {option}
          </option>
        ))}
      </select>
      sản phẩm
    </label>
  );
}
