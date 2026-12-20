"use client";

import { useParams } from "next/navigation";
import { ChatUsageUsersPage } from "@/components/admin/ChatUsageUsersPage";
import { ErrorState } from "@/components/common/ErrorState";

export default function AdminChatUsageUsers() {
  const params = useParams<{ date: string }>();

  if (!params.date) return <ErrorState message="Không tìm thấy ngày." />;

  return <ChatUsageUsersPage date={params.date} />;
}
