import type { ReactNode } from "react";
export const metadata = { title: "鼠尾草咖啡厅 · 窗边手帐" };
export default function Layout({ children }: { children: ReactNode }) {
  return <html lang="zh-CN"><body>{children}</body></html>;
}
