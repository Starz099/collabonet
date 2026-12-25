// Shell notice for any persona with pending personal manager invites (GET /account -> pending_manager_invites).
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { MailPlus } from "lucide-react";
import { useAuth } from "../account/AuthContext.jsx";
import { useApp } from "../../store.jsx";
import { Button, Modal } from "../../components/ui.jsx";
import ManagerInvites from "./ManagerInvites.jsx";

// After accepting, open the creator's workspace (the switcher lists it once the account reloads).
export function useOpenManagedWorkspace() {
  const { choose } = useApp() || {};
  const nav = useNavigate();
  return (invite) => {
    if (!invite?.creator_id) return;
    choose?.({ side: "creator", id: invite.creator_id, manager_id: invite.id });
    setTimeout(() => nav("/creator/dashboard"), 0);
  };
}

export default function InviteNotice() {
  const auth = useAuth();
  const [open, setOpen] = useState(false);
  const openWorkspace = useOpenManagedWorkspace();
  const n = Number(auth?.account?.pending_manager_invites) || 0;
  if (!n && !open) return null;
  return (
    <>
      {n > 0 && (
        <div data-testid="manager-invite-notice" className="flex flex-wrap items-center gap-2 border-b border-blue-200 bg-blue-50 px-5 py-2 text-[13px] text-info">
          <MailPlus size={14} />
          <span className="flex-1">You are invited to manage {n === 1 ? "a creator" : `${n} creators`}.</span>
          <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>Review {n === 1 ? "invite" : "invites"}</Button>
        </div>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title="Manager invites" wide>
        <ManagerInvites onAccepted={(invite) => { setOpen(false); openWorkspace(invite); }} />
      </Modal>
    </>
  );
}
