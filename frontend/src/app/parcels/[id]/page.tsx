import ParcelView from "@/components/ParcelView";

export default async function ParcelPage(props: PageProps<"/parcels/[id]">) {
  const { id } = await props.params;
  return <ParcelView id={id} />;
}
