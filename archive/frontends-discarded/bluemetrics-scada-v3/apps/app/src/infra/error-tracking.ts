import { Plan } from "src/lib/account-plans";
import React from "react";

const isDebugMode = (): boolean => process.env.NODE_ENV === "development";

export const captureError = (error: Error) => {
  if (isDebugMode()) console.error(error);
};

export const captureWarning = (message: string, error?: unknown) => {
  if (isDebugMode()) console.warn(message, error);
};

export const addToErrorLog = (breadcrumbs: any) => {};

type UserData = {
  id: string;
  email: string;
  plan: Plan;
};

export const setUserContext = (user: UserData | null) => {};

export const setFlagsContext = (flagsEnabled: string[]) => {};

export const setErrorContext = (
  name: string,
  context: any,
) => {};

// A simple ErrorBoundary fallback
export class ErrorBoundary extends React.Component<{ fallback?: any, children?: React.ReactNode }, { hasError: boolean }> {
  constructor(props: { fallback?: any, children?: React.ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError(error: any) {
    return { hasError: true };
  }

  componentDidCatch(error: any, errorInfo: any) {
    console.error("ErrorBoundary caught an error", error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback || React.createElement("div", null, "Something went wrong.");
    }
    return this.props.children;
  }
}

