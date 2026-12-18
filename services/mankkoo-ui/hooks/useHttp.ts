import { useCallback, useEffect, useState } from 'react';
import axios from 'axios';
import withReactContent from 'sweetalert2-react-content';
import Swal from 'sweetalert2';

import { API_BASE } from '@/api/ApiUrl';

const MySwal = withReactContent(Swal);

export function useGetHttp<Type>(apiPath: string, enabled: boolean=true): {isFetching: boolean, fetchedData?: Type, setFetchedData?: unknown, error?: string, refetch: () => void } {

    const [isFetching, setIsFetching] = useState<boolean>(false);
    const [error, setError] = useState<string>();
    const [fetchedData, setFetchedData] = useState<Type>();
    const [refetchCount, setRefetchCount] = useState<number>(0);

    // fetches the same path again, e.g. after the data was changed by a POST or PATCH
    const refetch = useCallback(() => setRefetchCount(count => count + 1), []);

    useEffect(() => {
        async function fetchData() {
            setIsFetching(true);
            try {
                const response = await axios.get<Type>(`${API_BASE}/${apiPath.replace(/^\//, '')}`);
                setFetchedData(response.data);
            } catch (error) {
                let errorMessage = 'Failed to fetch data from ';
                
                if (error instanceof Error) {
                    errorMessage = error.message
                } 
                setError(errorMessage);
            }

            setIsFetching(false);
        }

        if (enabled) fetchData();
    }, [apiPath, enabled, refetchCount]);

    return {
        isFetching,
        fetchedData,
        setFetchedData,
        error,
        refetch
    }
}

export function postJson(apiPath: string, body: {[key: string]: unknown}, successMsg?: string, failureMsg?: string, onSuccess?: () => void) {

    axios.post(`${API_BASE}/${apiPath.replace(/^\//, '')}`,
        body,
        { headers: {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*'
        }} )
    .then(_ => {
        onSuccess?.();
        MySwal.fire({
            title: 'Success!',
            text: successMsg ? successMsg : 'Resource was created',
            icon: 'success',
            confirmButtonText: 'Cool'})
    })
    .catch(error => {
        console.error(error);
        // a 400 says what is wrong with the request, in words meant for the user
        const reason = error.response?.status === 400 ? error.response.data?.message : undefined;
        MySwal.fire({
            title: 'Error!',
            text: reason || failureMsg || 'There was a problem with creating a resource',
            icon: 'error',
            confirmButtonText: 'Ok'
        })
    })
}

export function patchJson(apiPath: string, body: {[key: string]: unknown}, successMsg?: string, failureMsg?: string, onSuccess?: () => void) {

    axios.patch(`${API_BASE}/${apiPath.replace(/^\//, '')}`,
        body,
        { headers: {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*'
        }} )
    .then(_ => {
        onSuccess?.();
        MySwal.fire({
            title: 'Success!',
            text: successMsg ? successMsg : 'Resource was updated',
            icon: 'success',
            confirmButtonText: 'Cool'})
    })
    .catch(error => {
        console.error(error);
        MySwal.fire({
            title: 'Error!',
            text: failureMsg ? failureMsg : 'There was a problem with updating a resource',
            icon: 'error',
            confirmButtonText: 'Ok'
        })
    })
}

// resolves to true when the resource was deleted, so that the caller can reload what it shows
export async function deleteJson(apiPath: string, successMsg?: string, failureMsg?: string): Promise<boolean> {

    try {
        await axios.delete(`${API_BASE}/${apiPath.replace(/^\//, '')}`);
    } catch (error) {
        console.error(error);
        const reason = axios.isAxiosError(error) && error.response?.status === 404 ? error.response.data?.message : undefined;
        await MySwal.fire({
            title: 'Error!',
            text: reason || failureMsg || 'There was a problem with deleting a resource',
            icon: 'error',
            confirmButtonText: 'Ok'
        })
        return false;
    }

    await MySwal.fire({
        title: 'Success!',
        text: successMsg ? successMsg : 'Resource was deleted',
        icon: 'success',
        confirmButtonText: 'Cool'})
    return true;
}

export function uploadFile(apiPath: string, file: File) {
    const data = new FormData();
    data.set('operations', file);

    axios.post(`${API_BASE}/${apiPath.replace(/^\//, '')}`,
        data,
        { headers: {
            'Content-Type': 'multipart/form-data',
            'Content-Length': `${file.size}`,
        }} )
    .then(_ => {
        MySwal.fire({
            title: 'Success!',
            text: 'File uploaded correctly',
            icon: 'success',
            confirmButtonText: 'Cool'})
    })
    .catch(error => {
        console.error(error);
        // a 400 says why the file was refused, in words meant for the user
        const reason = error.response?.status === 400 ? error.response.data?.details : undefined;
        MySwal.fire({
            title: 'Error!',
            text: reason || 'There was a problem with file upload',
            icon: 'error',
            confirmButtonText: 'Ok'
        })
    });
}
