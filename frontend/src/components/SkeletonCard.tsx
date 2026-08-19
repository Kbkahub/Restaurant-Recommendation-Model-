export function SkeletonCard() {
  return (
    <div className="rounded-[20px] border border-outline/20 bg-surface p-6 soft-shadow">
      <div className="skeleton mb-3 h-7 w-2/3 rounded-md" />
      <div className="mb-4 flex gap-2">
        <div className="skeleton h-6 w-20 rounded-full" />
        <div className="skeleton h-6 w-16 rounded-full" />
        <div className="skeleton h-6 w-28 rounded-full" />
      </div>
      <div className="skeleton h-20 w-full rounded-lg" />
    </div>
  );
}
