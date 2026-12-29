import App from "@/components/App"; import { MODULES } from "@/lib/modules"; import { notFound } from "next/navigation"; import type { Metadata } from "next";
export const dynamicParams = false;
export function generateStaticParams() { return MODULES.map(m => ({ module: m.id })); }
export async function generateMetadata({ params }: { params: Promise<{ module: string }> }): Promise<Metadata> { const { module } = await params; const m = MODULES.find(x => x.id === module); return { title: `${m?.title ?? "Research"} | VedicSiddhanta Solar Observatory`, description: m?.sub }; }
export default async function P({ params }: { params: Promise<{ module: string }> }) { const { module } = await params; if (!MODULES.some(m => m.id === module)) notFound(); return <App initial={module} />; }
